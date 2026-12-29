import html
import logging
from decimal import Decimal

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, Message
from pydantic import ValidationError as PydanticValidationError

from app.bot.filters.role import HasPermissionFilter
from app.bot.keyboards.payment import (
    PaymentReceiptConfirmCallback,
    PaymentVerifyCallback,
    build_payment_verification_keyboard,
    build_receipt_confirm_keyboard,
)
from app.core.exceptions import CartPilotError
from app.core.permissions import Permission
from app.models.enums import OrderState
from app.schemas.payment import (
    PaymentAttachmentType,
    PaymentRead,
    PaymentSubmitInput,
)
from app.schemas.store import StorePaymentInfoUpdate, StoreSettingsRead
from app.schemas.user import AuthContext
from app.services.auth_service import AuthService
from app.services.order_service import OrderService
from app.services.payment_service import PaymentService
from app.services.store_service import StoreService

logger = logging.getLogger(__name__)
router = Router(name="payment")

_DENIED_MESSAGE = "You do not have permission to perform this action."

_RECEIPT_KEYWORDS = (
    "رسید کارت به کارت",
    "شماره پیگیری",
    "با موفقیت انتقال",
    "به کارت",
    "از کارت",
    "شماره مرجع",
    "کد پیگیری",
    "انتقال وجه",
    "payment receipt",
    "tracking number",
    "reference number",
    "transaction id",
)


def _looks_like_payment_receipt(text: str | None) -> bool:
    """Detect pasted Persian/English bank transfer receipts deterministically."""
    if not text:
        return False
    lowered = text.lower()
    matches = sum(1 for kw in _RECEIPT_KEYWORDS if kw in lowered)
    return matches >= 2 or "رسید کارت به کارت" in lowered or "شماره پیگیری" in lowered


def format_store_payment_info(store: StoreSettingsRead) -> str:
    """Format store bank card info for Telegram HTML messages."""
    if not store.is_payment_configured:
        return (
            "Payment card details have not been configured yet. "
            "Please contact the store administrator."
        )
    lines = [f"<b>Payment Information — {html.escape(store.store_name)}</b>"]
    if store.bank_name:
        lines.append(f"Bank: {html.escape(store.bank_name)}")
    lines.append(f"Card number: <code>{html.escape(store.card_number or '')}</code>")
    lines.append(f"Card holder: {html.escape(store.card_holder_name or '')}")
    if store.iban:
        lines.append(f"IBAN / Shaba: <code>{html.escape(store.iban)}</code>")
    if store.payment_instructions:
        lines.append(f"\n{html.escape(store.payment_instructions)}")
    lines.append(
        "\nAfter transferring, send your receipt photo, PDF, or full text receipt "
        "(or use <code>/pay &lt;order_id&gt; &lt;receipt&gt;</code>)."
    )
    return "\n".join(lines)


def _format_money(amount: Decimal) -> str:
    return f"{amount:,.0f}" if amount == int(amount) else f"{amount:,.2f}"


def _format_payment_summary(
    payment: PaymentRead,
    *,
    customer_telegram_id: int | None = None,
) -> str:
    lines = [
        f"<b>Payment #{payment.id}</b> — Order <code>#{payment.order_id}</code>",
        f"Amount: <code>{_format_money(payment.amount)}</code>",
        f"Status: <code>{payment.status.value}</code>",
    ]
    if customer_telegram_id is not None:
        lines.append(f"Customer Telegram ID: <code>{customer_telegram_id}</code>")
    if payment.attachments:
        att = payment.attachments[0]
        if att.attachment_type == PaymentAttachmentType.TEXT.value:
            escaped = html.escape(att.attachment)
            if "\n" in att.attachment:
                lines.append(f"Receipt text:\n<pre>{escaped}</pre>")
            else:
                lines.append(f"Receipt text: <code>{escaped}</code>")
        else:
            lines.append(f"Attachment type: <code>{html.escape(att.attachment_type)}</code>")
    return "\n".join(lines)


async def notify_payment_verifiers(
    bot: Bot | None,
    auth_service: AuthService,
    payment: PaymentRead,
    *,
    customer_telegram_id: int,
) -> None:
    """Notify active owner/admin accounts with the receipt and Approve/Reject buttons."""
    if bot is None:
        return

    verifier_ids = await auth_service.list_verifier_telegram_ids()
    if not verifier_ids:
        logger.warning("No active payment verifiers found to notify")
        return

    text = "<b>New Payment Receipt</b>\n" + _format_payment_summary(
        payment, customer_telegram_id=customer_telegram_id
    )
    keyboard = build_payment_verification_keyboard(payment.id)
    attachment = payment.attachments[0] if payment.attachments else None

    for tg_id in verifier_ids:
        try:
            if attachment and attachment.attachment_type == PaymentAttachmentType.PHOTO.value:
                await bot.send_photo(
                    chat_id=tg_id,
                    photo=attachment.attachment,
                    caption=text,
                    reply_markup=keyboard,
                )
            elif attachment and attachment.attachment_type == PaymentAttachmentType.DOCUMENT.value:
                await bot.send_document(
                    chat_id=tg_id,
                    document=attachment.attachment,
                    caption=text,
                    reply_markup=keyboard,
                )
            else:
                await bot.send_message(
                    chat_id=tg_id,
                    text=text,
                    reply_markup=keyboard,
                )
        except Exception:
            logger.warning(
                "Failed to deliver payment notification to verifier",
                extra={"verifier_telegram_id": tg_id, "payment_id": payment.id},
                exc_info=True,
            )


def _parse_pay_caption(caption: str | None) -> int | None:
    """Parse ``/pay <order_id>`` from a photo or document caption."""
    if not caption:
        return None
    parts = caption.strip().split()
    if len(parts) < 2:
        return None
    cmd = parts[0].split("@", 1)[0].lower()
    if cmd != "/pay":
        return None
    order_token = parts[1].lstrip("#")
    if not order_token.isdigit() or int(order_token) <= 0:
        return None
    return int(order_token)


@router.message(F.photo & F.caption.regexp(r"^/pay(@\w+)?\s"))
async def handle_payment_photo(
    message: Message,
    auth: AuthContext,
    auth_service: AuthService,
    payment_service: PaymentService,
) -> None:
    """Handle image payment receipt uploaded with caption ``/pay <order_id>``."""
    order_id = _parse_pay_caption(message.caption)
    if order_id is None or not message.photo:
        await message.answer(
            "Usage: upload a receipt photo with caption <code>/pay &lt;id&gt;</code>."
        )
        return

    file_id = message.photo[-1].file_id
    try:
        payment = await payment_service.submit_payment_proof(
            auth,
            PaymentSubmitInput(
                order_id=order_id,
                attachment=file_id,
                attachment_type=PaymentAttachmentType.PHOTO,
            ),
        )
    except CartPilotError as exc:
        await message.answer(html.escape(exc.message))
        return

    await notify_payment_verifiers(
        message.bot, auth_service, payment, customer_telegram_id=auth.telegram_id
    )
    await message.answer(
        f"Receipt photo received for order <code>#{order_id}</code> "
        f"(Payment <code>#{payment.id}</code>). "
        "An administrator will review and verify your payment shortly."
    )


@router.message(F.document & F.caption.regexp(r"^/pay(@\w+)?\s"))
async def handle_payment_document(
    message: Message,
    auth: AuthContext,
    auth_service: AuthService,
    payment_service: PaymentService,
) -> None:
    """Handle document payment receipt uploaded with caption ``/pay <order_id>``."""
    order_id = _parse_pay_caption(message.caption)
    if order_id is None or not message.document:
        await message.answer(
            "Usage: send a receipt file with caption <code>/pay &lt;id&gt;</code>."
        )
        return

    file_id = message.document.file_id
    try:
        payment = await payment_service.submit_payment_proof(
            auth,
            PaymentSubmitInput(
                order_id=order_id,
                attachment=file_id,
                attachment_type=PaymentAttachmentType.DOCUMENT,
            ),
        )
    except CartPilotError as exc:
        await message.answer(html.escape(exc.message))
        return

    await notify_payment_verifiers(
        message.bot, auth_service, payment, customer_telegram_id=auth.telegram_id
    )
    await message.answer(
        f"Receipt document received for order <code>#{order_id}</code> "
        f"(Payment <code>#{payment.id}</code>). "
        "An administrator will review and verify your payment shortly."
    )


@router.message(Command("pay"))
async def cmd_pay_text(
    message: Message,
    command: CommandObject,
    auth: AuthContext,
    auth_service: AuthService,
    payment_service: PaymentService,
) -> None:
    """Submit a text payment receipt: ``/pay <order_id> <tracking code or reference>``."""
    raw = (command.args or "").strip()
    parts = raw.split(maxsplit=1) if raw else []
    if len(parts) < 2:
        await message.answer(
            "<b>Submit Payment Proof</b>\n"
            "• Text receipt: <code>/pay &lt;order_id&gt; &lt;tracking_code_or_note&gt;</code>\n"
            "• Image / PDF receipt: upload the file with caption "
            "<code>/pay &lt;order_id&gt;</code>"
        )
        return

    order_token = parts[0].lstrip("#")
    if not order_token.isdigit() or int(order_token) <= 0:
        await message.answer("order_id must be a positive integer.")
        return

    order_id = int(order_token)
    receipt_text = parts[1].strip()
    try:
        payment = await payment_service.submit_payment_proof(
            auth,
            PaymentSubmitInput(
                order_id=order_id,
                attachment=receipt_text,
                attachment_type=PaymentAttachmentType.TEXT,
            ),
        )
    except CartPilotError as exc:
        await message.answer(html.escape(exc.message))
        return

    await notify_payment_verifiers(
        message.bot, auth_service, payment, customer_telegram_id=auth.telegram_id
    )
    await message.answer(
        f"Payment reference received for order <code>#{order_id}</code> "
        f"(Payment <code>#{payment.id}</code>). "
        "An administrator will review and verify your payment shortly."
    )


@router.message(Command("pendingpayments"), HasPermissionFilter(Permission.VIEW_PAYMENTS))
async def cmd_pending_payments(
    message: Message,
    auth: AuthContext,
    payment_service: PaymentService,
) -> None:
    """List pending payments with inline verification buttons for authorized admins."""
    payments = await payment_service.get_pending_payments(auth, limit=20)
    if not payments:
        await message.answer("There are no pending payments to review.")
        return

    can_verify = auth.has_permission(Permission.VERIFY_PAYMENTS)
    for payment in payments:
        text = _format_payment_summary(payment)
        keyboard = build_payment_verification_keyboard(payment.id) if can_verify else None
        attachment = payment.attachments[0] if payment.attachments else None

        if attachment and attachment.attachment_type == PaymentAttachmentType.PHOTO.value:
            await message.answer_photo(
                photo=attachment.attachment,
                caption=text,
                reply_markup=keyboard,
            )
        elif attachment and attachment.attachment_type == PaymentAttachmentType.DOCUMENT.value:
            await message.answer_document(
                document=attachment.attachment,
                caption=text,
                reply_markup=keyboard,
            )
        else:
            await message.answer(text, reply_markup=keyboard)


@router.message(Command("pendingpayments"))
async def cmd_pending_payments_denied(message: Message) -> None:
    await message.answer(_DENIED_MESSAGE)


@router.callback_query(
    PaymentVerifyCallback.filter(),
    HasPermissionFilter(Permission.VERIFY_PAYMENTS),
)
async def handle_payment_verify_callback(
    callback: CallbackQuery,
    callback_data: PaymentVerifyCallback,
    auth: AuthContext,
    payment_service: PaymentService,
) -> None:
    """Explicit admin approval/rejection handler with replay protection."""
    try:
        if callback_data.action == "approve":
            result = await payment_service.approve_payment(auth, callback_data.payment_id)
            decision_label = "✅ APPROVED"
            customer_note = (
                f"Your payment <code>#{result.payment.id}</code> for order "
                f"<code>#{result.payment.order_id}</code> has been <b>approved</b>! "
                "Your order is now confirmed."
            )
        else:
            result = await payment_service.reject_payment(auth, callback_data.payment_id)
            decision_label = "❌ REJECTED"
            customer_note = (
                f"Your payment <code>#{result.payment.id}</code> for order "
                f"<code>#{result.payment.order_id}</code> was <b>rejected</b>. "
                "You can submit a new receipt using "
                f"<code>/pay {result.payment.order_id} &lt;tracking_code&gt;</code> "
                f"or upload a photo with caption <code>/pay {result.payment.order_id}</code>."
            )
    except CartPilotError as exc:
        await callback.answer(exc.message, show_alert=True)
        # Remove stale buttons if already processed.
        if isinstance(callback.message, Message):
            try:
                await callback.message.edit_reply_markup(reply_markup=None)
            except Exception:
                logger.debug("Could not clear stale inline keyboard", exc_info=True)
        return

    actor_label = html.escape(f"@{auth.username}" if auth.username else str(auth.telegram_id))
    stamp = (
        f"\n\n<b>{decision_label}</b> by {actor_label} "
        f"(order state: <code>{result.order_state.value}</code>)"
    )

    if isinstance(callback.message, Message):
        try:
            if callback.message.photo or callback.message.document:
                updated_caption = (callback.message.caption or "") + stamp
                await callback.message.edit_caption(caption=updated_caption, reply_markup=None)
            else:
                updated_text = (callback.message.text or "") + stamp
                await callback.message.edit_text(text=updated_text, reply_markup=None)
        except Exception:
            logger.debug("Could not update verification message text", exc_info=True)

    await callback.answer(f"Payment #{result.payment.id} {result.payment.status.value}.")

    if result.customer_telegram_id and callback.bot is not None:
        try:
            await callback.bot.send_message(
                chat_id=result.customer_telegram_id,
                text=customer_note,
            )
        except Exception:
            logger.warning(
                "Failed to notify customer of payment decision",
                extra={
                    "customer_telegram_id": result.customer_telegram_id,
                    "payment_id": result.payment.id,
                },
                exc_info=True,
            )


@router.callback_query(PaymentVerifyCallback.filter())
async def handle_payment_verify_denied(callback: CallbackQuery) -> None:
    await callback.answer(_DENIED_MESSAGE, show_alert=True)


@router.message(Command("paymentinfo"))
async def cmd_paymentinfo(message: Message, store_service: StoreService) -> None:
    """Display the store's bank card details and payment instructions."""
    settings = await store_service.get_settings()
    await message.answer(format_store_payment_info(settings))


@router.message(Command("setcard"), HasPermissionFilter(Permission.MANAGE_ADMINS))
async def cmd_setcard(
    message: Message,
    command: CommandObject,
    auth: AuthContext,
    store_service: StoreService,
) -> None:
    """Owner-only: ``/setcard card_number | holder_name | [bank] | [iban] | [note]``."""
    raw = (command.args or "").strip()
    parts = [p.strip() for p in raw.split("|")] if raw else []
    if len(parts) < 2 or not parts[0] or not parts[1]:
        await message.answer(
            "Usage: <code>/setcard &lt;card_number&gt; | &lt;card_holder_name&gt; | "
            "[bank_name] | [iban] | [note]</code>"
        )
        return

    try:
        saved = await store_service.update_payment_info(
            auth,
            StorePaymentInfoUpdate(
                card_number=parts[0],
                card_holder_name=parts[1],
                bank_name=parts[2] if len(parts) >= 3 else None,
                iban=parts[3] if len(parts) >= 4 else None,
                payment_instructions=parts[4] if len(parts) >= 5 else None,
            ),
        )
    except (CartPilotError, PydanticValidationError) as exc:
        await message.answer(html.escape(str(exc)))
        return

    await message.answer("Updated store payment info!\n\n" + format_store_payment_info(saved))


@router.message(Command("setcard"))
async def cmd_setcard_denied(message: Message) -> None:
    await message.answer(_DENIED_MESSAGE)


@router.message(F.text & ~F.text.startswith("/") & F.text.func(_looks_like_payment_receipt))
async def handle_untagged_receipt_text(
    message: Message,
    auth: AuthContext,
    order_service: OrderService,
) -> None:
    """Intercept pasted bank transfer receipts before the LLM and ask for confirmation."""
    await _prompt_receipt_confirmation(message, auth, order_service, kind_label="text receipt")


@router.message(F.photo | F.document)
async def handle_untagged_payment_media(
    message: Message,
    auth: AuthContext,
    order_service: OrderService,
) -> None:
    """When a user sends a photo/document without ``/pay <id>``, ask to confirm if awaiting."""
    await _prompt_receipt_confirmation(message, auth, order_service, kind_label="file")


async def _prompt_receipt_confirmation(
    message: Message,
    auth: AuthContext,
    order_service: OrderService,
    *,
    kind_label: str,
) -> None:
    orders = await order_service.list_own_orders(auth, limit=20)
    awaiting = [o for o in orders if o.state == OrderState.AWAITING_PAYMENT]

    if not awaiting:
        await message.answer(
            f"I received your {kind_label}, but you don't have any orders awaiting payment "
            "right now. Use /orders to check your orders."
        )
        return

    # Limit inline buttons so the message stays compact.
    shown = awaiting[:5]
    keyboard = build_receipt_confirm_keyboard(shown)
    if len(shown) == 1:
        order = shown[0]
        prompt = (
            f"You have order <code>#{order.id}</code> awaiting payment "
            f"(<code>{_format_money(order.total_cost)}</code>).\n"
            "Should I submit this as your payment receipt?"
        )
    else:
        prompt = (
            "You have multiple orders awaiting payment. "
            "Which order is this payment receipt for?"
        )
    # Reply directly to the uploaded media/text so the callback can read it verbatim.
    await message.reply(prompt, reply_markup=keyboard)


@router.callback_query(PaymentReceiptConfirmCallback.filter())
async def handle_receipt_confirm_callback(
    callback: CallbackQuery,
    callback_data: PaymentReceiptConfirmCallback,
    auth: AuthContext,
    auth_service: AuthService,
    payment_service: PaymentService,
) -> None:
    """Submit an untagged photo/document/text receipt after the customer explicitly confirms."""
    if callback_data.order_id == 0:
        if isinstance(callback.message, Message):
            try:
                await callback.message.edit_text(
                    "Payment receipt submission cancelled.",
                    reply_markup=None,
                )
            except Exception:
                logger.debug("Could not edit cancelled receipt message", exc_info=True)
        await callback.answer("Cancelled.")
        return

    original = (
        callback.message.reply_to_message if isinstance(callback.message, Message) else None
    )
    if original is not None and original.photo:
        attachment = original.photo[-1].file_id
        att_type = PaymentAttachmentType.PHOTO
    elif original is not None and original.document:
        attachment = original.document.file_id
        att_type = PaymentAttachmentType.DOCUMENT
    elif original is not None and original.text:
        attachment = original.text
        att_type = PaymentAttachmentType.TEXT
    else:
        await callback.answer(
            "Could not find the original receipt. Please submit it again with /pay <id>.",
            show_alert=True,
        )
        return

    try:
        payment = await payment_service.submit_payment_proof(
            auth,
            PaymentSubmitInput(
                order_id=callback_data.order_id,
                attachment=attachment,
                attachment_type=att_type,
            ),
        )
    except CartPilotError as exc:
        await callback.answer(exc.message, show_alert=True)
        if isinstance(callback.message, Message):
            try:
                await callback.message.edit_reply_markup(reply_markup=None)
            except Exception:
                logger.debug("Could not clear confirmation keyboard", exc_info=True)
        return

    await notify_payment_verifiers(
        callback.bot, auth_service, payment, customer_telegram_id=auth.telegram_id
    )
    if isinstance(callback.message, Message):
        try:
            await callback.message.edit_text(
                f"Receipt submitted for order <code>#{payment.order_id}</code> "
                f"(Payment <code>#{payment.id}</code>). "
                "An administrator will review and verify your payment shortly.",
                reply_markup=None,
            )
        except Exception:
            logger.debug("Could not update confirmation message", exc_info=True)
    await callback.answer("Receipt submitted!")
