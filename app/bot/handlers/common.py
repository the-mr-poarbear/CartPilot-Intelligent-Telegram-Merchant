import html
from decimal import Decimal

from aiogram import F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import Message

from app.agents.customer.agent import CustomerAgent
from app.bot.formatting import markdown_to_telegram_html
from app.bot.handlers.payment import notify_payment_verifiers
from app.core.exceptions import CartPilotError
from app.core.permissions import Permission
from app.schemas.payment import PaymentRead
from app.schemas.user import AuthContext
from app.services.auth_service import AuthService
from app.services.catalog_service import CatalogService
from app.services.llm_client import LLMProviderError
from app.services.order_service import OrderService
from app.services.payment_service import PaymentService
from app.services.store_service import StoreService
from app.tools.customer.registry import CustomerToolExecutor

router = Router(name="common")


def _format_money(amount: Decimal) -> str:
    return f"{amount:,.0f}" if amount == int(amount) else f"{amount:,.2f}"


@router.message(CommandStart())
async def cmd_start(message: Message, auth: AuthContext) -> None:
    """Welcome new and returning users."""
    display_name = html.escape(auth.firstname or "there")
    lines = [
        f"Welcome to <b>CartPilot</b>, {display_name}!",
        "<i>An Intelligent Merchant for Telegram.</i>",
        "",
        f"Your account is active with role: <code>{auth.role.value}</code>.",
        "Use /help to see available commands.",
    ]
    await message.answer("\n".join(lines))


@router.message(Command("help"))
async def cmd_help(message: Message, auth: AuthContext) -> None:
    """Show commands available for the caller's role."""
    lines = [
        "<b>CartPilot Commands</b>",
        "/start — Register and greet CartPilot",
        "/help — Show available commands",
        "/myrole — Show your Telegram ID and current role",
        "",
        "<b>Catalog</b>",
        "/categories [parent_id] — Browse categories",
        "/category &lt;id&gt; — View category details and attributes",
        "/products [keyword] — Search active products",
        "/product &lt;id&gt; — View product details",
        "/orders — List your recent orders",
        "/order &lt;id&gt; — View order details",
        "/paymentinfo — View store card number and payment instructions",
        "/pay &lt;order_id&gt; &lt;text&gt; — Submit text payment proof (or upload photo/PDF)",
    ]
    if auth.has_permission(Permission.MANAGE_CATEGORIES):
        lines.extend(
            [
                "",
                "<b>Catalog Admin</b>",
                "/addcategory &lt;name&gt; | [desc] | [parent_id]",
                "/addattr &lt;cat_id&gt; | &lt;name&gt; | &lt;type&gt; | [req] | [filt] | [unit]",
            ]
        )
    if auth.has_permission(Permission.MANAGE_PRODUCTS):
        lines.extend(
            [
                "/addproduct &lt;cat_id&gt; | &lt;name&gt; | &lt;price&gt; | &lt;stock&gt; | "
                "[desc] | [k=v]",
                "/archiveproduct &lt;id&gt; — Archive a product",
            ]
        )
    if auth.has_permission(Permission.MANAGE_INVENTORY):
        lines.append("/setstock &lt;id&gt; &lt;set|increase|decrease&gt; &lt;qty&gt;")
    if auth.has_permission(Permission.VIEW_PAYMENTS):
        lines.append("/pendingpayments — Review pending payment receipts")
    if auth.has_permission(Permission.VIEW_ADMINS):
        lines.extend(["", "<b>Administration</b>", "/admins — List staff accounts"])
    if auth.has_permission(Permission.MANAGE_ADMINS):
        lines.extend(
            [
                "/addadmin &lt;telegram_id&gt; [admin|support] — Grant staff role",
                "/removeadmin &lt;telegram_id&gt; — Revoke staff role",
                "/setcard &lt;card&gt; | &lt;holder&gt; | [bank] | [iban] | [note]",
            ]
        )
    lines.extend(
        [
            "",
            "<i>Send any plain-language message to chat with CartPilot's shopping assistant.</i>",
        ]
    )
    await message.answer("\n".join(lines))


@router.message(Command("orders"))
async def cmd_orders(
    message: Message,
    auth: AuthContext,
    order_service: OrderService,
) -> None:
    """List the authenticated customer's recent orders."""
    orders = await order_service.list_own_orders(auth, limit=10)
    if not orders:
        await message.answer("You don't have any orders yet.")
        return

    lines = ["<b>Your Orders</b>"]
    for order in orders:
        lines.append(
            f"• <code>#{order.id}</code> — <code>{order.state.value}</code> — "
            f"<code>{_format_money(order.total_cost)}</code> ({len(order.items)} item(s))"
        )
    lines.append("\nUse <code>/order &lt;id&gt;</code> for full details.")
    await message.answer("\n".join(lines))


@router.message(Command("order"))
async def cmd_order(
    message: Message,
    command: CommandObject,
    auth: AuthContext,
    order_service: OrderService,
) -> None:
    """Show details for a single order (ownership or VIEW_ORDERS enforced)."""
    raw = (command.args or "").strip()
    if not raw.isdigit() or int(raw) <= 0:
        await message.answer("Usage: <code>/order &lt;order_id&gt;</code>")
        return

    try:
        order = await order_service.get_order(auth, int(raw))
    except CartPilotError as exc:
        await message.answer(html.escape(exc.message))
        return

    lines = [
        f"<b>Order #{order.id}</b>",
        f"Status: <code>{order.state.value}</code>",
        f"Total: <code>{_format_money(order.total_cost)}</code>",
        f"Address: {html.escape(order.address)}",
        f"Phone: <code>{html.escape(order.phone_number)}</code>",
        "",
        "<b>Items:</b>",
    ]
    for item in order.items:
        lines.append(
            f"• {html.escape(item.product_name)} × {item.quantity} "
            f"@ <code>{_format_money(item.price_per_item)}</code>"
        )
    await message.answer("\n".join(lines))


@router.message(Command("myrole"))
async def cmd_myrole(message: Message, auth: AuthContext) -> None:
    """Return the authenticated caller's Telegram ID, role, and account status."""
    status_label = "active" if auth.is_active else "inactive"
    lines = [
        "<b>Your Account</b>",
        f"Telegram ID: <code>{auth.telegram_id}</code>",
        f"Role: <code>{auth.role.value}</code>",
        f"Status: <code>{status_label}</code>",
    ]
    await message.answer("\n".join(lines))


@router.message(F.text & ~F.text.startswith("/"))
async def customer_chat_handler(
    message: Message,
    auth: AuthContext,
    auth_service: AuthService,
    catalog_service: CatalogService,
    order_service: OrderService,
    payment_service: PaymentService,
    store_service: StoreService,
    customer_agent: CustomerAgent | None = None,
) -> None:
    """Route natural-language messages through the LangGraph Customer Agent."""
    if customer_agent is None or not message.text:
        await message.answer(
            "The AI shopping assistant is currently unavailable. Use /help for commands."
        )
        return

    async def _on_payment_submitted(payment: PaymentRead) -> None:
        await notify_payment_verifiers(
            message.bot, auth_service, payment, customer_telegram_id=auth.telegram_id
        )

    tool_executor = CustomerToolExecutor(
        auth=auth,
        auth_service=auth_service,
        catalog_service=catalog_service,
        order_service=order_service,
        payment_service=payment_service,
        store_service=store_service,
        on_payment_submitted=_on_payment_submitted,
        raw_user_text=message.text,
    )
    try:
        reply = await customer_agent.handle_message(
            telegram_id=auth.telegram_id,
            user_text=message.text,
            tool_executor=tool_executor,
        )
    except LLMProviderError as exc:
        await message.answer(html.escape(exc.message))
        return

    await message.answer(markdown_to_telegram_html(reply))
