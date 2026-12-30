import html
import logging
from decimal import Decimal
from typing import Any

from aiogram import F, Router
from aiogram.types import CallbackQuery, Message

from app.agents.admin.agent import AdminAgent
from app.agents.customer.agent import CustomerAgent
from app.bot import messages as msg
from app.bot.handlers.browse import resolve_back_category_id
from app.bot.keyboards.browse import build_products_keyboard
from app.bot.keyboards.pagination import PageCallback, build_pagination_keyboard
from app.core.exceptions import CartPilotError
from app.core.permissions import Permission
from app.models.enums import OrderState
from app.schemas.catalog import ProductSearchFilters
from app.schemas.user import AuthContext
from app.services.auth_service import AuthService
from app.services.catalog_service import CatalogService
from app.services.order_service import OrderService
from app.services.payment_service import PaymentService

logger = logging.getLogger(__name__)
router = Router(name="pagination")

_DENIED_MESSAGE = msg.PERMISSION_DENIED


def _fmt_money(amount: Decimal) -> str:
    return f"{amount:,.0f}" if amount == int(amount) else f"{amount:,.2f}"


def _build_product_filters(raw: dict[str, Any], *, limit: int, offset: int) -> ProductSearchFilters:
    return ProductSearchFilters(
        category_id=raw.get("category_id"),
        min_price=Decimal(str(raw["min_price"])) if raw.get("min_price") is not None else None,
        max_price=Decimal(str(raw["max_price"])) if raw.get("max_price") is not None else None,
        keyword=raw.get("keyword"),
        attributes=raw.get("attributes") or {},
        in_stock_only=bool(raw.get("in_stock_only", False)),
        include_inactive=bool(raw.get("include_inactive", False)),
        sort_by=raw.get("sort_by", "newest"),
        limit=min(50, limit + 1),
        offset=offset,
    )


@router.callback_query(F.data == "pg_noop")
async def handle_page_noop(callback: CallbackQuery) -> None:
    await callback.answer()


@router.callback_query(PageCallback.filter())
async def handle_pagination_callback(
    callback: CallbackQuery,
    callback_data: PageCallback,
    auth: AuthContext,
    auth_service: AuthService,
    catalog_service: CatalogService,
    order_service: OrderService,
    payment_service: PaymentService,
    customer_agent: CustomerAgent | None = None,
    admin_agent: AdminAgent | None = None,
) -> None:
    """Serve the requested page directly from PostgreSQL and sync agent checkpoint state."""
    resource = callback_data.resource
    limit = max(1, min(callback_data.limit, 50))
    offset = max(0, callback_data.offset)

    try:
        text, has_more, custom_keyboard = await _fetch_page_and_sync_state(
            resource=resource,
            limit=limit,
            offset=offset,
            auth=auth,
            auth_service=auth_service,
            catalog_service=catalog_service,
            order_service=order_service,
            payment_service=payment_service,
            customer_agent=customer_agent,
            admin_agent=admin_agent,
        )
    except CartPilotError as exc:
        await callback.answer(exc.message, show_alert=True)
        return

    keyboard = custom_keyboard or build_pagination_keyboard(
        resource=resource,
        offset=offset,
        limit=limit,
        has_more=has_more,
    )
    if isinstance(callback.message, Message):
        try:
            await callback.message.edit_text(text, reply_markup=keyboard)
        except Exception:
            logger.debug("Could not edit paginated message", exc_info=True)
    await callback.answer()


async def _fetch_page_and_sync_state(
    *,
    resource: str,
    limit: int,
    offset: int,
    auth: AuthContext,
    auth_service: AuthService,
    catalog_service: CatalogService,
    order_service: OrderService,
    payment_service: PaymentService,
    customer_agent: CustomerAgent | None,
    admin_agent: AdminAgent | None,
) -> tuple[str, bool, Any]:
    page_num = (offset // max(1, limit)) + 1

    # --- Customer resources ---
    if resource == "c_products":
        saved = await customer_agent.get_state_values(auth.telegram_id) if customer_agent else {}
        raw_criteria = saved.get("search_criteria") or {}
        filters = _build_product_filters(
            raw_criteria,
            limit=limit,
            offset=offset,
        )
        raw = await catalog_service.find_products(filters, actor=auth)
        has_more = len(raw) > limit
        items = raw[:limit]
        if customer_agent is not None:
            summaries = [
                {
                    "rank": idx,
                    "product_id": p.id,
                    "name": p.name,
                    "price": _fmt_money(p.price),
                    "inventory": p.inventory,
                    "category": p.category_name,
                }
                for idx, p in enumerate(items, start=1)
            ]
            await customer_agent.update_state_values(
                auth.telegram_id,
                {
                    "last_search_results": summaries,
                    "current_view": {
                        "type": "product_list",
                        "category_id": raw_criteria.get("category_id"),
                        "sort_by": raw_criteria.get("sort_by", "newest"),
                        "offset": offset,
                        "limit": limit,
                        "include_subcategories": True,
                    },
                    "last_pagination": {
                        "resource": "c_products",
                        "offset": offset,
                        "limit": limit,
                        "has_more": has_more,
                    },
                },
            )
        back_cat_id = await resolve_back_category_id(
            catalog_service, raw_criteria.get("category_id")
        )
        kb = build_products_keyboard(
            items,
            offset=offset,
            limit=limit,
            has_more=has_more,
            back_category_id=back_cat_id,
        )
        header = msg.PRODUCTS_PAGE_TITLE.format(page_num=page_num)
        body = msg.PRODUCTS_NONE_ON_PAGE if not items else msg.PRODUCTS_TAP_HINT
        return header + body, has_more, kb

    if resource == "c_orders":
        raw = await order_service.list_own_orders(
            auth,
            limit=min(50, limit + 1),
            offset=offset,
        )
        has_more = len(raw) > limit
        orders = raw[:limit]
        if customer_agent is not None:
            summaries = [
                {
                    "rank": idx,
                    "order_id": o.id,
                    "state": o.state.value,
                    "total_cost": str(o.total_cost),
                    "item_count": len(o.items),
                }
                for idx, o in enumerate(orders, start=1)
            ]
            await customer_agent.update_state_values(
                auth.telegram_id,
                {
                    "last_order_results": summaries,
                    "last_pagination": {
                        "resource": "c_orders",
                        "offset": offset,
                        "limit": limit,
                        "has_more": has_more,
                    },
                },
            )
        lines = [msg.ORDERS_PAGE_TITLE.format(page_num=page_num)]
        if not orders:
            lines.append(msg.ORDERS_PAGE_EMPTY)
        for idx, o in enumerate(orders, start=1):
            lines.append(
                f"{idx}. <code>#{o.id}</code> — <code>{o.state.value}</code> — "
                f"<code>{_fmt_money(o.total_cost)}</code> ({len(o.items)} item(s))"
            )
        return "\n".join(lines), has_more, None

    # --- Admin resources (strict RBAC checks!) ---
    if resource == "a_products":
        AuthService.authorize(auth, Permission.MANAGE_PRODUCTS)
        saved = await admin_agent.get_state_values(auth.telegram_id) if admin_agent else {}
        filters = _build_product_filters(
            saved.get("product_filters") or {},
            limit=limit,
            offset=offset,
        )
        raw = await catalog_service.find_products(filters, actor=auth)
        has_more = len(raw) > limit
        items = raw[:limit]
        if admin_agent is not None:
            summaries = [
                {
                    "rank": idx,
                    "product_id": p.id,
                    "name": p.name,
                    "price": str(p.price),
                    "inventory": p.inventory,
                    "is_active": p.is_active,
                }
                for idx, p in enumerate(items, start=1)
            ]
            await admin_agent.update_state_values(
                auth.telegram_id,
                {
                    "last_product_results": summaries,
                    "last_pagination": {
                        "resource": "a_products",
                        "offset": offset,
                        "limit": limit,
                        "has_more": has_more,
                    },
                },
            )
        lines = [msg.ADMIN_PRODUCTS_PAGE_TITLE.format(page_num=page_num)]
        for idx, p in enumerate(items, start=1):
            tag = "" if p.is_active else " [archived]"
            lines.append(
                f"{idx}. <code>#{p.id}</code> <b>{html.escape(p.name)}</b>{tag} — "
                f"<code>{_fmt_money(p.price)}</code> (stock: {p.inventory})"
            )
        return "\n".join(lines), has_more, None

    if resource == "a_orders":
        AuthService.authorize(auth, Permission.VIEW_ORDERS)
        saved = await admin_agent.get_state_values(auth.telegram_id) if admin_agent else {}
        order_filters = saved.get("order_filters") or {}
        state_val = OrderState(order_filters["state"]) if order_filters.get("state") else None
        raw = await order_service.list_orders(
            auth,
            state=state_val,
            user_id=order_filters.get("user_id"),
            limit=min(50, limit + 1),
            offset=offset,
        )
        has_more = len(raw) > limit
        orders = raw[:limit]
        if admin_agent is not None:
            summaries = [
                {
                    "rank": idx,
                    "order_id": o.id,
                    "user_id": o.user_id,
                    "state": o.state.value,
                    "total_cost": str(o.total_cost),
                }
                for idx, o in enumerate(orders, start=1)
            ]
            await admin_agent.update_state_values(
                auth.telegram_id,
                {
                    "last_order_results": summaries,
                    "last_pagination": {
                        "resource": "a_orders",
                        "offset": offset,
                        "limit": limit,
                        "has_more": has_more,
                    },
                },
            )
        lines = [msg.ADMIN_ORDERS_PAGE_TITLE.format(page_num=page_num)]
        for idx, o in enumerate(orders, start=1):
            lines.append(
                f"{idx}. <code>#{o.id}</code> (user #{o.user_id}) — "
                f"<code>{o.state.value}</code> — <code>{_fmt_money(o.total_cost)}</code>"
            )
        return "\n".join(lines), has_more, None

    if resource == "a_customers":
        AuthService.authorize(auth, Permission.VIEW_CUSTOMERS)
        raw = await auth_service.get_customers(
            auth,
            limit=min(50, limit + 1),
            offset=offset,
        )
        has_more = len(raw) > limit
        customers = raw[:limit]
        if admin_agent is not None:
            await admin_agent.update_state_values(
                auth.telegram_id,
                {
                    "last_pagination": {
                        "resource": "a_customers",
                        "offset": offset,
                        "limit": limit,
                        "has_more": has_more,
                    }
                },
            )
        lines = [msg.ADMIN_CUSTOMERS_PAGE_TITLE.format(page_num=page_num)]
        for idx, c in enumerate(customers, start=1):
            uname = f" (@{html.escape(c.username)})" if c.username else ""
            lines.append(f"{idx}. <code>#{c.id}</code> TG:{c.telegram_id}{uname}")
        return "\n".join(lines), has_more, None

    if resource == "a_payments":
        AuthService.authorize(auth, Permission.VIEW_PAYMENTS)
        raw = await payment_service.get_pending_payments(
            auth,
            limit=min(50, limit + 1),
            offset=offset,
        )
        has_more = len(raw) > limit
        payments = raw[:limit]
        if admin_agent is not None:
            await admin_agent.update_state_values(
                auth.telegram_id,
                {
                    "last_pagination": {
                        "resource": "a_payments",
                        "offset": offset,
                        "limit": limit,
                        "has_more": has_more,
                    }
                },
            )
        lines = [msg.ADMIN_PAYMENTS_PAGE_TITLE.format(page_num=page_num)]
        for idx, p in enumerate(payments, start=1):
            lines.append(
                f"{idx}. Payment <code>#{p.id}</code> (Order #{p.order_id}) — "
                f"<code>{_fmt_money(p.amount)}</code>"
            )
        return "\n".join(lines), has_more, None

    return msg.PAGINATION_UNKNOWN_RESOURCE, False, None
