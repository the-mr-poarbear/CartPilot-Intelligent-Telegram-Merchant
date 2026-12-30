import html
import logging

from aiogram import Bot, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, Message

from app.bot import messages as msg
from app.bot.filters.role import HasPermissionFilter
from app.bot.keyboards.ticket import TicketActionCallback, build_ticket_keyboard
from app.core.exceptions import CartPilotError
from app.core.permissions import Permission
from app.models.enums import TicketStatus
from app.schemas.ticket import TicketDetailRead
from app.schemas.user import AuthContext
from app.services.auth_service import AuthService
from app.services.ticket_service import TicketService

logger = logging.getLogger(__name__)
router = Router(name="ticket")

_DENIED_MESSAGE = msg.PERMISSION_DENIED


def format_ticket_card(ticket: TicketDetailRead) -> str:
    """Format a support ticket card with clickable customer contact link and order context."""
    name = html.escape(ticket.customer_firstname or msg.TICKET_CARD_DEFAULT_CUSTOMER)
    if ticket.customer_username:
        uname = html.escape(ticket.customer_username)
        contact = (
            f'@{uname} (<a href="tg://user?id={ticket.customer_telegram_id}">'
            f"{msg.TICKET_CARD_OPEN_CHAT}</a>)"
        )
    else:
        contact = f'<a href="tg://user?id={ticket.customer_telegram_id}">{name}</a>'

    lines = [
        msg.TICKET_CARD_TITLE.format(ticket_id=ticket.id, status=ticket.status.value),
        msg.TICKET_CARD_CUSTOMER_LINE.format(
            contact=contact,
            telegram_id=ticket.customer_telegram_id,
        ),
    ]
    if ticket.customer_phone:
        lines.append(msg.TICKET_CARD_PHONE_LINE.format(phone=html.escape(ticket.customer_phone)))
    if ticket.order_id is not None:
        total_str = ""
        if ticket.order_total_cost is not None:
            formatted = (
                f"{ticket.order_total_cost:,.0f}"
                if ticket.order_total_cost == int(ticket.order_total_cost)
                else f"{ticket.order_total_cost:,.2f}"
            )
            total_str = f" — {formatted}"
        state_str = f" ({ticket.order_state.value})" if ticket.order_state else ""
        lines.append(
            msg.TICKET_CARD_ORDER_LINE.format(
                order_id=ticket.order_id,
                state_str=state_str,
                total_str=total_str,
            )
        )
    if ticket.assigned_admin_telegram_id is not None:
        admin_label = (
            f"@{html.escape(ticket.assigned_admin_username)}"
            if ticket.assigned_admin_username
            else str(ticket.assigned_admin_telegram_id)
        )
        lines.append(msg.TICKET_CARD_ASSIGNED_LINE.format(admin_label=admin_label))
    lines.append(msg.TICKET_CARD_REASON_BLOCK.format(reason=html.escape(ticket.reason)))
    return "\n".join(lines)


async def notify_support_staff(
    bot: Bot | None,
    auth_service: AuthService,
    ticket: TicketDetailRead,
) -> None:
    """Notify active owner/admin/support accounts about a new support ticket."""
    if bot is None:
        return

    staff_ids = await auth_service.list_support_telegram_ids()
    if not staff_ids:
        logger.warning("No active support staff found to notify", extra={"ticket_id": ticket.id})
        return

    text = msg.TICKET_NEW_HEADER + format_ticket_card(ticket)
    keyboard = build_ticket_keyboard(ticket.id, ticket.status)

    for tg_id in staff_ids:
        try:
            await bot.send_message(chat_id=tg_id, text=text, reply_markup=keyboard)
        except Exception:
            logger.warning(
                "Failed to notify support staff member",
                extra={"staff_telegram_id": tg_id, "ticket_id": ticket.id},
                exc_info=True,
            )


@router.message(Command("tickets"), HasPermissionFilter(Permission.VIEW_TICKETS))
async def cmd_tickets(
    message: Message,
    command: CommandObject,
    auth: AuthContext,
    ticket_service: TicketService,
) -> None:
    """List support tickets: ``/tickets [open|assigned|resolved]``."""
    raw = (command.args or "").strip().lower()
    status_filter: TicketStatus | None = None
    if raw:
        try:
            status_filter = TicketStatus(raw)
        except ValueError:
            await message.answer(msg.TICKETS_USAGE)
            return

    tickets = await ticket_service.get_tickets(auth, status=status_filter, limit=15, offset=0)
    if not tickets:
        label = f" with status <code>{status_filter.value}</code>" if status_filter else ""
        await message.answer(msg.TICKETS_EMPTY.format(status_suffix=label))
        return

    can_manage = auth.has_permission(Permission.MANAGE_TICKETS)
    for ticket in tickets:
        keyboard = build_ticket_keyboard(ticket.id, ticket.status) if can_manage else None
        await message.answer(format_ticket_card(ticket), reply_markup=keyboard)


@router.message(Command("tickets"))
async def cmd_tickets_denied(message: Message) -> None:
    await message.answer(_DENIED_MESSAGE)


@router.callback_query(
    TicketActionCallback.filter(),
    HasPermissionFilter(Permission.MANAGE_TICKETS),
)
async def handle_ticket_action_callback(
    callback: CallbackQuery,
    callback_data: TicketActionCallback,
    auth: AuthContext,
    ticket_service: TicketService,
) -> None:
    """Assign or resolve a ticket via inline buttons."""
    try:
        if callback_data.action == "assign":
            ticket = await ticket_service.assign_ticket(auth, callback_data.ticket_id)
            notice = msg.TICKET_ASSIGNED_TOAST.format(ticket_id=ticket.id)
        else:
            ticket = await ticket_service.resolve_ticket(auth, callback_data.ticket_id)
            notice = msg.TICKET_RESOLVED_TOAST.format(ticket_id=ticket.id)
    except CartPilotError as exc:
        await callback.answer(exc.message, show_alert=True)
        if isinstance(callback.message, Message):
            try:
                await callback.message.edit_reply_markup(reply_markup=None)
            except Exception:
                logger.debug("Could not clear stale ticket keyboard", exc_info=True)
        return

    if isinstance(callback.message, Message):
        try:
            await callback.message.edit_text(
                format_ticket_card(ticket),
                reply_markup=build_ticket_keyboard(ticket.id, ticket.status),
            )
        except Exception:
            logger.debug("Could not update ticket message", exc_info=True)

    await callback.answer(notice)

    if ticket.status == TicketStatus.RESOLVED and callback.bot is not None:
        try:
            await callback.bot.send_message(
                chat_id=ticket.customer_telegram_id,
                text=msg.TICKET_RESOLVED_CUSTOMER.format(ticket_id=ticket.id),
            )
        except Exception:
            logger.warning(
                "Failed to notify customer of resolved ticket",
                extra={"customer_telegram_id": ticket.customer_telegram_id},
                exc_info=True,
            )


@router.callback_query(TicketActionCallback.filter())
async def handle_ticket_action_denied(callback: CallbackQuery) -> None:
    await callback.answer(_DENIED_MESSAGE, show_alert=True)
