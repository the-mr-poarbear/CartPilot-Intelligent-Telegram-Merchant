from decimal import Decimal
from typing import Literal

from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.bot import messages as msg
from app.schemas.catalog import CategoryRead, ProductRead


class CatNavCallback(CallbackData, prefix="ncat"):
    """Navigate categories (``category_id=0`` means root categories)."""

    category_id: int
    mode: Literal["open", "all"] = "open"


class ProdNavCallback(CallbackData, prefix="nprd"):
    """Open extended details for a single product."""

    product_id: int


class OrderProdCallback(CallbackData, prefix="nbuy"):
    """Hand off ordering a viewed product to the Customer AI Agent."""

    product_id: int


class BackNavCallback(CallbackData, prefix="nbk"):
    """Return to previous list or categories root."""

    target: Literal["cats", "list"]


def _format_btn_price(price: Decimal) -> str:
    return f"{price:,.0f}" if price == int(price) else f"{price:,.2f}"


def _truncate_label(text: str, max_len: int = 26) -> str:
    cleaned = text.strip()
    if len(cleaned) <= max_len:
        return cleaned
    return cleaned[: max_len - 1].rstrip() + "…"


def build_categories_keyboard(
    categories: list[CategoryRead],
    *,
    parent_id: int | None = None,
    parent_name: str | None = None,
    grandparent_id: int | None = None,
    show_all_products_button: bool = False,
) -> InlineKeyboardMarkup:
    """Build interactive category buttons (+ optional 'View all products' and Back)."""
    rows: list[list[InlineKeyboardButton]] = []

    if show_all_products_button and parent_id is not None:
        label = (
            msg.BTN_VIEW_ALL_IN_CATEGORY.format(name=_truncate_label(parent_name, 22))
            if parent_name
            else msg.BTN_VIEW_ALL_PRODUCTS_HERE
        )
        rows.append(
            [
                InlineKeyboardButton(
                    text=label,
                    callback_data=CatNavCallback(category_id=parent_id, mode="all").pack(),
                )
            ]
        )

    for cat in categories:
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"📁 {_truncate_label(cat.name, 34)}",
                    callback_data=CatNavCallback(category_id=cat.id, mode="open").pack(),
                )
            ]
        )

    if parent_id is not None:
        back_id = grandparent_id if grandparent_id is not None else 0
        rows.append(
            [
                InlineKeyboardButton(
                    text=msg.BTN_BACK,
                    callback_data=CatNavCallback(category_id=back_id, mode="open").pack(),
                )
            ]
        )

    return InlineKeyboardMarkup(inline_keyboard=rows)


def build_products_keyboard(
    products: list[ProductRead],
    *,
    offset: int,
    limit: int,
    has_more: bool,
    back_category_id: int | None = None,
) -> InlineKeyboardMarkup:
    """Build 10-per-page product buttons showing ``Name — Price`` + pagination + Back."""
    from app.bot.keyboards.pagination import PageCallback

    rows: list[list[InlineKeyboardButton]] = []
    for p in products:
        price_str = _format_btn_price(p.price)
        btn_text = f"{_truncate_label(p.name, 24)} — {price_str}"
        rows.append(
            [
                InlineKeyboardButton(
                    text=btn_text,
                    callback_data=ProdNavCallback(product_id=p.id).pack(),
                )
            ]
        )

    if offset > 0 or has_more:
        page_num = (offset // max(1, limit)) + 1
        nav_row: list[InlineKeyboardButton] = []
        if offset > 0:
            nav_row.append(
                InlineKeyboardButton(
                    text=msg.BTN_PREV,
                    callback_data=PageCallback(
                        resource="c_products",
                        offset=max(0, offset - limit),
                        limit=limit,
                    ).pack(),
                )
            )
        nav_row.append(
            InlineKeyboardButton(
                text=msg.BTN_PAGE.format(page_num=page_num),
                callback_data="pg_noop",
            )
        )
        if has_more:
            nav_row.append(
                InlineKeyboardButton(
                    text=msg.BTN_NEXT,
                    callback_data=PageCallback(
                        resource="c_products",
                        offset=offset + limit,
                        limit=limit,
                    ).pack(),
                )
            )
        rows.append(nav_row)

    back_id = back_category_id if back_category_id is not None else 0
    rows.append(
        [
            InlineKeyboardButton(
                text=msg.BTN_BACK_TO_CATEGORIES,
                callback_data=CatNavCallback(category_id=back_id, mode="open").pack(),
            )
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def build_product_detail_keyboard(
    *,
    product_id: int,
    has_stock: bool,
) -> InlineKeyboardMarkup:
    """Build Order + Back buttons for a viewed product detail card."""
    rows: list[list[InlineKeyboardButton]] = []
    if has_stock:
        rows.append(
            [
                InlineKeyboardButton(
                    text=msg.BTN_ORDER_PRODUCT,
                    callback_data=OrderProdCallback(product_id=product_id).pack(),
                )
            ]
        )
    rows.append(
        [
            InlineKeyboardButton(
                text=msg.BTN_BACK_TO_LIST,
                callback_data=BackNavCallback(target="list").pack(),
            ),
            InlineKeyboardButton(
                text=msg.BTN_CATEGORIES,
                callback_data=BackNavCallback(target="cats").pack(),
            ),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)
