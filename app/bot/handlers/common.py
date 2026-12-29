import html
from decimal import Decimal

from aiogram import F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import BufferedInputFile, Message

from app.agents.admin.agent import AdminAgent, AgentReply
from app.agents.customer.agent import CustomerAgent
from app.bot.formatting import markdown_to_telegram_html
from app.bot.handlers.payment import notify_payment_verifiers
from app.bot.keyboards.pagination import build_pagination_keyboard
from app.core.exceptions import CartPilotError
from app.core.permissions import STAFF_ROLES, Permission
from app.schemas.payment import PaymentRead
from app.schemas.user import AuthContext
from app.services.auth_service import AuthService
from app.services.batch_import_service import BatchImportExportService
from app.services.catalog_service import CatalogService
from app.services.llm_client import LLMProviderError
from app.services.order_service import OrderService
from app.services.payment_service import PaymentService
from app.services.store_service import StoreService
from app.tools.admin.registry import AdminToolExecutor
from app.tools.customer.registry import CustomerToolExecutor

router = Router(name="common")

# Staff-only chat mode preference (customers are NEVER allowed into admin mode).
_staff_chat_mode: dict[int, str] = {}


def get_effective_chat_mode(auth: AuthContext) -> str:
    """Resolve chat agent strictly from DB role (staff may opt down to customer mode)."""
    if auth.role not in STAFF_ROLES:
        return "customer"
    return _staff_chat_mode.get(auth.telegram_id, "admin")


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
                "/csvtemplate &lt;categories|attrs|products&gt;",
                "/exportcategories /exportattrs /exportproducts",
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
    if auth.role in STAFF_ROLES:
        lines.extend(
            [
                "",
                "<b>Chat Mode</b>",
                "/mode customer|admin — Switch between shopping and admin AI chat",
            ]
        )
    lines.extend(
        [
            "",
            "<i>Send any plain-language message to chat with CartPilot.</i>",
        ]
    )
    await message.answer("\n".join(lines))


@router.message(Command("mode"))
async def cmd_mode(message: Message, command: CommandObject, auth: AuthContext) -> None:
    """Let authorized staff switch between Admin and Customer chat modes."""
    if auth.role not in STAFF_ROLES:
        await message.answer("You do not have permission to switch to admin mode.")
        return

    arg = (command.args or "").strip().lower()
    if arg not in ("customer", "admin"):
        current = get_effective_chat_mode(auth)
        await message.answer(
            f"Current mode: <code>{current}</code>\n"
            "Usage: <code>/mode customer</code> or <code>/mode admin</code>"
        )
        return

    _staff_chat_mode[auth.telegram_id] = arg
    await message.answer(f"Switched chat mode to <code>{arg}</code>.")


@router.message(Command("orders"))
async def cmd_orders(
    message: Message,
    auth: AuthContext,
    order_service: OrderService,
    customer_agent: CustomerAgent | None = None,
) -> None:
    """List the authenticated customer's recent orders with pagination buttons."""
    page_limit = 5
    raw_orders = await order_service.list_own_orders(auth, limit=page_limit + 1, offset=0)
    has_more = len(raw_orders) > page_limit
    orders = raw_orders[:page_limit]
    if not orders:
        await message.answer("You don't have any orders yet.")
        return

    if customer_agent is not None:
        await customer_agent.update_state_values(
            auth.telegram_id,
            {
                "last_order_results": [
                    {
                        "rank": idx,
                        "order_id": o.id,
                        "state": o.state.value,
                        "total_cost": str(o.total_cost),
                        "item_count": len(o.items),
                    }
                    for idx, o in enumerate(orders, start=1)
                ],
                "last_pagination": {
                    "resource": "c_orders",
                    "offset": 0,
                    "limit": page_limit,
                    "has_more": has_more,
                },
            },
        )

    lines = ["<b>Your Orders — Page 1</b>"]
    for idx, order in enumerate(orders, start=1):
        lines.append(
            f"{idx}. <code>#{order.id}</code> — <code>{order.state.value}</code> — "
            f"<code>{_format_money(order.total_cost)}</code> ({len(order.items)} item(s))"
        )
    lines.append("\nUse <code>/order &lt;id&gt;</code> for full details.")
    keyboard = build_pagination_keyboard(
        resource="c_orders",
        offset=0,
        limit=page_limit,
        has_more=has_more,
    )
    await message.answer("\n".join(lines), reply_markup=keyboard)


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
async def chat_router_handler(
    message: Message,
    auth: AuthContext,
    auth_service: AuthService,
    catalog_service: CatalogService,
    order_service: OrderService,
    payment_service: PaymentService,
    store_service: StoreService,
    batch_service: BatchImportExportService | None = None,
    customer_agent: CustomerAgent | None = None,
    admin_agent: AdminAgent | None = None,
) -> None:
    """Route natural-language messages deterministically by DB role."""
    if not message.text:
        return

    mode = get_effective_chat_mode(auth)
    result: AgentReply

    try:
        if mode == "admin":
            if admin_agent is None:
                await message.answer("The AI admin assistant is currently unavailable.")
                return

            async def _send_csv_document(filename: str, data: bytes) -> None:
                await message.answer_document(
                    BufferedInputFile(data, filename=filename),
                    caption=f"Exported <code>{html.escape(filename)}</code>.",
                )

            admin_executor = AdminToolExecutor(
                auth=auth,
                auth_service=auth_service,
                catalog_service=catalog_service,
                order_service=order_service,
                payment_service=payment_service,
                batch_service=batch_service,
                on_send_document=_send_csv_document,
            )
            result = await admin_agent.handle_message(
                auth=auth,
                user_text=message.text,
                tool_executor=admin_executor,
            )
        else:
            if customer_agent is None:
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
            result = await customer_agent.handle_message_with_meta(
                telegram_id=auth.telegram_id,
                user_text=message.text,
                tool_executor=tool_executor,
            )
    except LLMProviderError as exc:
        await message.answer(html.escape(exc.message))
        return

    reply_markup = None
    pg = result.pagination
    if pg and pg.get("resource"):
        reply_markup = build_pagination_keyboard(
            resource=pg["resource"],
            offset=int(pg.get("offset", 0)),
            limit=int(pg.get("limit", 10)),
            has_more=bool(pg.get("has_more", False)),
        )

    await message.answer(markdown_to_telegram_html(result.text), reply_markup=reply_markup)
