import html
from decimal import Decimal

from aiogram import F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import BufferedInputFile, Message

from app.agents.admin.agent import AdminAgent, AgentReply
from app.agents.customer.agent import CustomerAgent
from app.agents.trace import TraceEvent, format_trace_event_html
from app.bot import messages as msg
from app.bot.chat_mode import (
    get_effective_chat_mode,
    is_dev_mode_enabled,
    set_dev_mode,
    staff_chat_modes,
)
from app.bot.formatting import markdown_to_telegram_html
from app.bot.handlers.browse import build_ui_view_keyboard
from app.bot.handlers.payment import notify_payment_verifiers
from app.bot.handlers.ticket import notify_support_staff
from app.bot.keyboards.catalog_io import build_csv_import_arm_keyboard
from app.bot.keyboards.pagination import build_pagination_keyboard
from app.core.exceptions import CartPilotError
from app.core.permissions import STAFF_ROLES, Permission
from app.models.enums import UserRole
from app.schemas.payment import PaymentRead
from app.schemas.ticket import TicketDetailRead
from app.schemas.user import AuthContext
from app.services.auth_service import AuthService
from app.services.batch_import_service import BatchImportExportService
from app.services.catalog_service import CatalogService
from app.services.llm_client import LLMProviderError
from app.services.order_service import OrderService
from app.services.payment_service import PaymentService
from app.services.store_service import StoreService
from app.services.ticket_service import TicketService
from app.tools.admin.registry import AdminToolExecutor
from app.tools.customer.registry import CustomerToolExecutor

router = Router(name="common")

# Backwards-compatible alias for existing tests.
_staff_chat_mode = staff_chat_modes


def _format_money(amount: Decimal) -> str:
    return f"{amount:,.0f}" if amount == int(amount) else f"{amount:,.2f}"


@router.message(CommandStart())
async def cmd_start(message: Message, auth: AuthContext) -> None:
    """Welcome new and returning users."""
    display_name = html.escape(auth.firstname or "there")
    await message.answer(
        msg.START_WELCOME.format(display_name=display_name, role=auth.role.value)
    )


@router.message(Command("help"))
async def cmd_help(message: Message, auth: AuthContext) -> None:
    """Show commands available for the caller's role."""
    lines = [msg.HELP_HEADER]
    if auth.has_permission(Permission.MANAGE_CATEGORIES):
        lines.extend(["", msg.HELP_CATALOG_ADMIN_TITLE, msg.HELP_ADDCATEGORY, msg.HELP_ADDATTR])
    if auth.has_permission(Permission.MANAGE_PRODUCTS):
        lines.extend(
            [
                msg.HELP_ADDPRODUCT,
                msg.HELP_ARCHIVEPRODUCT,
                msg.HELP_CSVTEMPLATE,
                msg.HELP_EXPORT_CSV,
            ]
        )
    if auth.has_permission(Permission.MANAGE_INVENTORY):
        lines.append(msg.HELP_SETSTOCK)
    if auth.has_permission(Permission.VIEW_TICKETS):
        lines.append(msg.HELP_TICKETS)
    if auth.has_permission(Permission.VIEW_PAYMENTS):
        lines.append(msg.HELP_PENDING_PAYMENTS)
    if auth.has_permission(Permission.VIEW_ADMINS):
        lines.extend(["", msg.HELP_ADMIN_TITLE, msg.HELP_ADMINS])
    if auth.has_permission(Permission.MANAGE_ADMINS):
        lines.extend([msg.HELP_ADDADMIN, msg.HELP_REMOVEADMIN, msg.HELP_SETCARD])
    if auth.role == UserRole.OWNER:
        lines.append(msg.HELP_DEV_MODE)
    if auth.role in STAFF_ROLES:
        lines.extend(["", msg.HELP_CHAT_MODE_TITLE, msg.HELP_CHAT_MODE])
    lines.extend(["", msg.HELP_FOOTER])
    await message.answer("\n".join(lines))


@router.message(Command("mode"))
async def cmd_mode(message: Message, command: CommandObject, auth: AuthContext) -> None:
    """Let authorized staff switch between Admin and Customer chat modes."""
    if auth.role not in STAFF_ROLES:
        await message.answer(msg.MODE_DENIED)
        return

    arg = (command.args or "").strip().lower()
    if arg not in ("customer", "admin"):
        current = get_effective_chat_mode(auth)
        await message.answer(msg.MODE_USAGE.format(current=current))
        return

    _staff_chat_mode[auth.telegram_id] = arg
    await message.answer(msg.MODE_SWITCHED.format(mode=arg))


@router.message(Command("dev"))
async def cmd_dev(message: Message, auth: AuthContext) -> None:
    """Enable owner-only live LangGraph node trace messages."""
    if not set_dev_mode(auth, True):
        await message.answer(msg.DEV_DENIED)
        return
    await message.answer(msg.DEV_ENABLED)


@router.message(Command("dadev"))
async def cmd_dadev(message: Message, auth: AuthContext) -> None:
    """Disable owner-only live LangGraph node trace messages."""
    if not set_dev_mode(auth, False):
        await message.answer(msg.DEV_DENIED)
        return
    await message.answer(msg.DEV_DISABLED)


@router.message(Command("reset"))
async def cmd_reset(
    message: Message,
    auth: AuthContext,
    customer_agent: CustomerAgent | None = None,
    admin_agent: AdminAgent | None = None,
) -> None:
    """Reset the authenticated user's active AI conversation thread only."""
    mode = get_effective_chat_mode(auth)
    if mode == "admin":
        if admin_agent is not None:
            await admin_agent.reset_state(auth.telegram_id)
    elif customer_agent is not None:
        await customer_agent.reset_state(auth.telegram_id)
    await message.answer(msg.RESET_SUCCESS.format(mode=mode))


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
        await message.answer(msg.ORDERS_EMPTY)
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

    lines = [msg.ORDERS_PAGE_TITLE.format(page_num=1)]
    for idx, order in enumerate(orders, start=1):
        lines.append(
            f"{idx}. <code>#{order.id}</code> — <code>{order.state.value}</code> — "
            f"<code>{_format_money(order.total_cost)}</code> ({len(order.items)} item(s))"
        )
    lines.append(msg.ORDERS_MORE_HINT)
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
        await message.answer(msg.ORDER_USAGE)
        return

    try:
        order = await order_service.get_order(auth, int(raw))
    except CartPilotError as exc:
        await message.answer(html.escape(exc.message))
        return

    lines = [
        msg.ORDER_DETAIL_HEADER.format(
            order_id=order.id,
            state=order.state.value,
            total=_format_money(order.total_cost),
            address=html.escape(order.address),
            phone=html.escape(order.phone_number),
        )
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
    status_label = msg.STATUS_ACTIVE if auth.is_active else msg.STATUS_INACTIVE
    await message.answer(
        msg.MYROLE_CARD.format(
            telegram_id=auth.telegram_id,
            role=auth.role.value,
            status=status_label,
        )
    )


@router.message(F.text & ~F.text.startswith("/"))
async def chat_router_handler(
    message: Message,
    auth: AuthContext,
    auth_service: AuthService,
    catalog_service: CatalogService,
    order_service: OrderService,
    payment_service: PaymentService,
    store_service: StoreService,
    ticket_service: TicketService | None = None,
    batch_service: BatchImportExportService | None = None,
    customer_agent: CustomerAgent | None = None,
    admin_agent: AdminAgent | None = None,
) -> None:
    """Route natural-language messages deterministically by DB role."""
    if not message.text:
        return

    mode = get_effective_chat_mode(auth)
    result: AgentReply

    async def _send_trace(event: TraceEvent) -> None:
        await message.answer(format_trace_event_html(event))

    on_trace = _send_trace if is_dev_mode_enabled(auth) else None

    try:
        if mode == "admin":
            if admin_agent is None:
                await message.answer(msg.ADMIN_AGENT_UNAVAILABLE)
                return

            async def _send_csv_document(filename: str, data: bytes) -> None:
                await message.answer_document(
                    BufferedInputFile(data, filename=filename),
                    caption=msg.EXPORTED_CAPTION.format(filename=html.escape(filename)),
                )

            async def _prompt_csv_import(table: str) -> None:
                suggested = table if table in ("categories", "attrs", "products") else None
                prompt_text = (
                    msg.CSV_IMPORT_PROMPT_SUGGESTED.format(suggested=suggested)
                    if suggested
                    else msg.CSV_IMPORT_PROMPT_CHOOSE
                )
                await message.answer(
                    prompt_text,
                    reply_markup=build_csv_import_arm_keyboard(suggested),  # type: ignore[arg-type]
                )

            admin_executor = AdminToolExecutor(
                auth=auth,
                auth_service=auth_service,
                catalog_service=catalog_service,
                order_service=order_service,
                payment_service=payment_service,
                batch_service=batch_service,
                ticket_service=ticket_service,
                store_service=store_service,
                on_send_document=_send_csv_document,
                on_prompt_csv_import=_prompt_csv_import,
            )
            result = await admin_agent.handle_message(
                auth=auth,
                user_text=message.text,
                tool_executor=admin_executor,
                on_trace=on_trace,
            )
        else:
            if customer_agent is None:
                await message.answer(msg.CUSTOMER_AGENT_UNAVAILABLE)
                return

            async def _on_payment_submitted(payment: PaymentRead) -> None:
                await notify_payment_verifiers(
                    message.bot, auth_service, payment, customer_telegram_id=auth.telegram_id
                )

            async def _on_ticket_created(ticket: TicketDetailRead) -> None:
                await notify_support_staff(message.bot, auth_service, ticket)

            tool_executor = CustomerToolExecutor(
                auth=auth,
                auth_service=auth_service,
                catalog_service=catalog_service,
                order_service=order_service,
                payment_service=payment_service,
                store_service=store_service,
                ticket_service=ticket_service,
                on_payment_submitted=_on_payment_submitted,
                on_ticket_created=_on_ticket_created,
                raw_user_text=message.text,
            )
            result = await customer_agent.handle_message_with_meta(
                telegram_id=auth.telegram_id,
                user_text=message.text,
                tool_executor=tool_executor,
                on_trace=on_trace,
            )
    except LLMProviderError as exc:
        await message.answer(html.escape(exc.message))
        return

    reply_markup = None
    if result.ui_view:
        reply_markup = await build_ui_view_keyboard(
            ui_view=result.ui_view,
            auth=auth,
            catalog_service=catalog_service,
        )
    if reply_markup is None:
        pg = result.pagination
        if pg and pg.get("resource"):
            reply_markup = build_pagination_keyboard(
                resource=pg["resource"],
                offset=int(pg.get("offset", 0)),
                limit=int(pg.get("limit", 10)),
                has_more=bool(pg.get("has_more", False)),
            )

    await message.answer(markdown_to_telegram_html(result.text), reply_markup=reply_markup)
