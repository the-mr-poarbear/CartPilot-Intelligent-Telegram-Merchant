import html
import logging
from decimal import Decimal
from typing import Any

from aiogram import Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

from app.agents.customer.agent import CustomerAgent
from app.agents.trace import TraceEvent, format_trace_event_html
from app.bot import messages as msg
from app.bot.chat_mode import is_dev_mode_enabled
from app.bot.formatting import markdown_to_telegram_html
from app.bot.handlers.payment import notify_payment_verifiers
from app.bot.handlers.ticket import notify_support_staff
from app.bot.keyboards.browse import (
    BackNavCallback,
    CatNavCallback,
    OrderProdCallback,
    ProdNavCallback,
    build_categories_keyboard,
    build_product_detail_keyboard,
    build_products_keyboard,
)
from app.core.exceptions import CartPilotError
from app.schemas.catalog import ProductRead, ProductSearchFilters, ProductSortBy
from app.schemas.payment import PaymentRead
from app.schemas.ticket import TicketDetailRead
from app.schemas.user import AuthContext
from app.services.auth_service import AuthService
from app.services.catalog_service import CatalogService
from app.services.llm_client import LLMProviderError
from app.services.order_service import OrderService
from app.services.payment_service import PaymentService
from app.services.store_service import StoreService
from app.services.ticket_service import TicketService
from app.tools.customer.registry import CustomerToolExecutor

logger = logging.getLogger(__name__)
router = Router(name="browse")

PRODUCT_PAGE_SIZE = 10


def _fmt_price(price: Decimal) -> str:
    return f"{price:,.0f}" if price == int(price) else f"{price:,.2f}"


async def resolve_back_category_id(
    catalog_service: CatalogService,
    category_id: int | None,
) -> int | None:
    """Resolve where 'Back to categories' should navigate from a product list.

    - For a parent category (has subcategories), go back to that category's submenu.
    - For a leaf category (no subcategories), go up to its parent (or root ``None``)
      so tapping Back never reloads the exact same product list.
    """
    if category_id is None:
        return None
    children = await catalog_service.get_categories(parent_id=category_id)
    if children:
        return category_id
    try:
        detail = await catalog_service.get_category_details(category_id)
    except CartPilotError:
        return None
    return detail.parent_id


async def _safe_edit_text(
    message: Message,
    text: str,
    *,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> None:
    try:
        await message.edit_text(text, reply_markup=reply_markup)
    except TelegramBadRequest as exc:
        if "message is not modified" not in str(exc).lower():
            raise


def format_product_detail_card(product: ProductRead) -> str:
    status_tag = "" if product.is_active else msg.PRODUCT_ARCHIVED_TAG
    lines = [
        f"<b>#{product.id} {html.escape(product.name)}</b>{status_tag}",
        msg.PRODUCT_CATEGORY_LINE.format(
            category_name=html.escape(product.category_name),
            category_id=product.category_id,
        ),
        msg.PRODUCT_PRICE_STOCK_LINE.format(
            price=_fmt_price(product.price),
            inventory=product.inventory,
        ),
    ]
    if product.description:
        lines.append(f"\n{html.escape(product.description)}")
    if product.attributes:
        lines.append(msg.PRODUCT_SPECS_TITLE)
        for attr in product.attributes:
            unit_part = f" {html.escape(attr.unit)}" if attr.unit else ""
            lines.append(
                f"• {html.escape(attr.arg_name)}: "
                f"<code>{html.escape(attr.arg_value)}</code>{unit_part}"
            )
    return "\n".join(lines)


async def build_ui_view_keyboard(
    *,
    ui_view: dict[str, Any],
    auth: AuthContext,
    catalog_service: CatalogService,
) -> InlineKeyboardMarkup | None:
    """Hydrate an interactive inline keyboard from ``AgentReply.ui_view``."""
    vtype = ui_view.get("type")

    if vtype == "category_list":
        parent_id = ui_view.get("parent_id")
        cats = await catalog_service.get_categories(parent_id=parent_id)
        if not cats and parent_id is None:
            return None
        return build_categories_keyboard(
            cats,
            parent_id=parent_id,
            parent_name=ui_view.get("parent_name"),
            grandparent_id=ui_view.get("grandparent_id"),
            show_all_products_button=bool(ui_view.get("show_all_products_button", False)),
        )

    if vtype == "product_list":
        product_ids = ui_view.get("product_ids") or []
        products: list[ProductRead] = []
        for pid in product_ids:
            try:
                products.append(await catalog_service.get_product(int(pid), actor=auth))
            except CartPilotError:
                continue
        if not products:
            return None
        back_cat_id = await resolve_back_category_id(catalog_service, ui_view.get("category_id"))
        return build_products_keyboard(
            products,
            offset=int(ui_view.get("offset", 0)),
            limit=int(ui_view.get("limit", PRODUCT_PAGE_SIZE)),
            has_more=bool(ui_view.get("has_more", False)),
            back_category_id=back_cat_id,
        )

    if vtype == "product_detail":
        pid = ui_view.get("product_id")
        if pid is None:
            return None
        return build_product_detail_keyboard(
            product_id=int(pid),
            has_stock=bool(ui_view.get("has_stock", False)),
        )

    return None


async def _show_products_page(
    *,
    target_message: Message,
    auth: AuthContext,
    catalog_service: CatalogService,
    customer_agent: CustomerAgent | None,
    category_id: int | None,
    category_name: str | None,
    include_subcategories: bool,
    offset: int,
    limit: int = PRODUCT_PAGE_SIZE,
    sort_by: ProductSortBy = ProductSortBy.NEWEST,
    edit: bool = True,
) -> None:
    raw = await catalog_service.find_products(
        ProductSearchFilters(
            category_id=category_id,
            include_subcategories=include_subcategories,
            sort_by=sort_by,
            limit=min(50, limit + 1),
            offset=offset,
        ),
        actor=auth,
    )
    has_more = len(raw) > limit
    products = raw[:limit]
    page_num = (offset // max(1, limit)) + 1

    if customer_agent is not None:
        criteria: dict[str, Any] = {"limit": limit, "sort_by": sort_by.value}
        if category_id is not None:
            criteria["category_id"] = category_id
        await customer_agent.update_state_values(
            auth.telegram_id,
            {
                "search_criteria": criteria,
                "last_search_results": [
                    {
                        "rank": idx,
                        "product_id": p.id,
                        "name": p.name,
                        "price": _fmt_price(p.price),
                        "inventory": p.inventory,
                        "category": p.category_name,
                    }
                    for idx, p in enumerate(products, start=1)
                ],
                "current_view": {
                    "type": "product_list",
                    "category_id": category_id,
                    "category_name": category_name,
                    "sort_by": sort_by.value,
                    "offset": offset,
                    "limit": limit,
                    "include_subcategories": include_subcategories,
                },
                "last_pagination": {
                    "resource": "c_products",
                    "offset": offset,
                    "limit": limit,
                    "has_more": has_more,
                },
            },
        )

    title = (
        msg.PRODUCTS_CATEGORY_PAGE_TITLE.format(
            category_name=html.escape(category_name),
            page_num=page_num,
        )
        if category_name
        else msg.PRODUCTS_PAGE_TITLE.format(page_num=page_num)
    )
    text = title + msg.PRODUCTS_NONE_HERE if not products else title + msg.PRODUCTS_TAP_HINT

    back_cat_id = await resolve_back_category_id(catalog_service, category_id)
    keyboard = build_products_keyboard(
        products,
        offset=offset,
        limit=limit,
        has_more=has_more,
        back_category_id=back_cat_id,
    )
    if edit:
        await _safe_edit_text(target_message, text, reply_markup=keyboard)
    else:
        await target_message.answer(text, reply_markup=keyboard)


@router.callback_query(CatNavCallback.filter())
async def handle_category_nav(
    callback: CallbackQuery,
    callback_data: CatNavCallback,
    auth: AuthContext,
    catalog_service: CatalogService,
    customer_agent: CustomerAgent | None = None,
) -> None:
    """Open category subcategories (+ 'View all') or jump directly to products."""
    if not isinstance(callback.message, Message):
        await callback.answer()
        return

    parent_id = None if callback_data.category_id == 0 else callback_data.category_id
    parent_detail = None
    if parent_id is not None:
        try:
            parent_detail = await catalog_service.get_category_details(parent_id)
        except CartPilotError as exc:
            await callback.answer(exc.message, show_alert=True)
            return

    if callback_data.mode == "all":
        await _show_products_page(
            target_message=callback.message,
            auth=auth,
            catalog_service=catalog_service,
            customer_agent=customer_agent,
            category_id=parent_id,
            category_name=parent_detail.name if parent_detail else None,
            include_subcategories=True,
            offset=0,
            edit=True,
        )
        await callback.answer()
        return

    children = await catalog_service.get_categories(parent_id=parent_id)
    if children:
        if customer_agent is not None:
            await customer_agent.update_state_values(
                auth.telegram_id,
                {
                    "current_view": {
                        "type": "category_list",
                        "category_id": parent_id,
                        "category_name": parent_detail.name if parent_detail else None,
                    }
                },
            )
        header = (
            msg.CATEGORY_BROWSE_TITLE.format(name=html.escape(parent_detail.name))
            if parent_detail
            else msg.CATEGORIES_ROOT_TITLE
        )
        keyboard = build_categories_keyboard(
            children,
            parent_id=parent_id,
            parent_name=parent_detail.name if parent_detail else None,
            grandparent_id=parent_detail.parent_id if parent_detail else None,
            show_all_products_button=parent_id is not None,
        )
        await _safe_edit_text(callback.message, header, reply_markup=keyboard)
        await callback.answer()
        return

    # Leaf category -> jump straight into its products list!
    await _show_products_page(
        target_message=callback.message,
        auth=auth,
        catalog_service=catalog_service,
        customer_agent=customer_agent,
        category_id=parent_id,
        category_name=parent_detail.name if parent_detail else None,
        include_subcategories=True,
        offset=0,
        edit=True,
    )
    await callback.answer()


@router.callback_query(ProdNavCallback.filter())
async def handle_product_nav(
    callback: CallbackQuery,
    callback_data: ProdNavCallback,
    auth: AuthContext,
    catalog_service: CatalogService,
    customer_agent: CustomerAgent | None = None,
) -> None:
    """Display full product detail card with Order and Back buttons."""
    if not isinstance(callback.message, Message):
        await callback.answer()
        return

    try:
        product = await catalog_service.get_product(callback_data.product_id, actor=auth)
    except CartPilotError as exc:
        await callback.answer(exc.message, show_alert=True)
        return

    if customer_agent is not None:
        await customer_agent.update_state_values(
            auth.telegram_id,
            {
                "current_view": {
                    "type": "product_detail",
                    "category_id": product.category_id,
                    "category_name": product.category_name,
                    "product_id": product.id,
                    "product_name": product.name,
                }
            },
        )

    await _safe_edit_text(
        callback.message,
        format_product_detail_card(product),
        reply_markup=build_product_detail_keyboard(
            product_id=product.id,
            has_stock=product.inventory > 0,
        ),
    )
    await callback.answer()


@router.callback_query(BackNavCallback.filter())
async def handle_back_nav(
    callback: CallbackQuery,
    callback_data: BackNavCallback,
    auth: AuthContext,
    catalog_service: CatalogService,
    customer_agent: CustomerAgent | None = None,
) -> None:
    """Navigate back to root categories or the previously viewed product list page."""
    if not isinstance(callback.message, Message):
        await callback.answer()
        return

    if callback_data.target == "cats":
        cats = await catalog_service.get_categories(parent_id=None)
        if customer_agent is not None:
            await customer_agent.update_state_values(
                auth.telegram_id,
                {"current_view": {"type": "category_list", "category_id": None}},
            )
        await _safe_edit_text(
            callback.message,
            msg.CATEGORIES_ROOT_TITLE,
            reply_markup=build_categories_keyboard(cats),
        )
        await callback.answer()
        return

    saved = await customer_agent.get_state_values(auth.telegram_id) if customer_agent else {}
    criteria = saved.get("search_criteria") or {}
    last_pg = saved.get("last_pagination") or {}
    cat_id = criteria.get("category_id")
    cat_name = None
    if cat_id is not None:
        try:
            cat_name = (await catalog_service.get_category_details(int(cat_id))).name
        except CartPilotError:
            cat_id = None

    raw_sort = criteria.get("sort_by")
    try:
        sort_by = ProductSortBy(raw_sort) if raw_sort else ProductSortBy.NEWEST
    except ValueError:
        sort_by = ProductSortBy.NEWEST

    await _show_products_page(
        target_message=callback.message,
        auth=auth,
        catalog_service=catalog_service,
        customer_agent=customer_agent,
        category_id=cat_id,
        category_name=cat_name,
        include_subcategories=True,
        offset=int(last_pg.get("offset", 0)) if last_pg.get("resource") == "c_products" else 0,
        limit=int(last_pg.get("limit", PRODUCT_PAGE_SIZE)),
        sort_by=sort_by,
        edit=True,
    )
    await callback.answer()


@router.callback_query(OrderProdCallback.filter())
async def handle_order_product_handoff(
    callback: CallbackQuery,
    callback_data: OrderProdCallback,
    auth: AuthContext,
    auth_service: AuthService,
    catalog_service: CatalogService,
    order_service: OrderService,
    payment_service: PaymentService,
    store_service: StoreService,
    ticket_service: TicketService | None = None,
    customer_agent: CustomerAgent | None = None,
) -> None:
    """Hand off ordering the viewed product to the Customer AI Agent."""
    if not isinstance(callback.message, Message):
        await callback.answer()
        return

    try:
        product = await catalog_service.get_product(callback_data.product_id, actor=auth)
    except CartPilotError as exc:
        await callback.answer(exc.message, show_alert=True)
        return

    if product.inventory <= 0:
        await callback.answer(msg.PRODUCT_OUT_OF_STOCK, show_alert=True)
        return

    await callback.answer(msg.PRODUCT_ORDER_STARTING)

    if customer_agent is None:
        await callback.message.answer(
            msg.PRODUCT_ORDER_FALLBACK.format(
                name=html.escape(product.name),
                product_id=product.id,
            )
        )
        return

    await customer_agent.update_state_values(
        auth.telegram_id,
        {
            "current_view": {
                "type": "product_detail",
                "category_id": product.category_id,
                "category_name": product.category_name,
                "product_id": product.id,
                "product_name": product.name,
            }
        },
    )

    async def _on_payment_submitted(payment: PaymentRead) -> None:
        await notify_payment_verifiers(
            callback.bot, auth_service, payment, customer_telegram_id=auth.telegram_id
        )

    async def _on_ticket_created(ticket: TicketDetailRead) -> None:
        await notify_support_staff(callback.bot, auth_service, ticket)

    prompt = msg.PRODUCT_ORDER_PROMPT.format(name=product.name, product_id=product.id)
    executor = CustomerToolExecutor(
        auth=auth,
        auth_service=auth_service,
        catalog_service=catalog_service,
        order_service=order_service,
        payment_service=payment_service,
        store_service=store_service,
        ticket_service=ticket_service,
        on_payment_submitted=_on_payment_submitted,
        on_ticket_created=_on_ticket_created,
        raw_user_text=prompt,
    )
    async def _send_trace(event: TraceEvent) -> None:
        await callback.message.answer(format_trace_event_html(event))

    on_trace = _send_trace if is_dev_mode_enabled(auth) else None

    try:
        result = await customer_agent.handle_message_with_meta(
            telegram_id=auth.telegram_id,
            user_text=prompt,
            tool_executor=executor,
            on_trace=on_trace,
        )
    except LLMProviderError as exc:
        await callback.message.answer(html.escape(exc.message))
        return

    await callback.message.answer(markdown_to_telegram_html(result.text))
