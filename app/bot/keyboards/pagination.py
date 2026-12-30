from typing import Literal

from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.bot import messages as msg

PaginationResource = Literal[
    "c_products",
    "c_orders",
    "a_products",
    "a_orders",
    "a_customers",
    "a_payments",
]


class PageCallback(CallbackData, prefix="pg"):
    """Compact pagination callback (well under Telegram's 64-byte limit)."""

    resource: PaginationResource
    offset: int
    limit: int


def build_pagination_keyboard(
    *,
    resource: PaginationResource,
    offset: int,
    limit: int,
    has_more: bool,
) -> InlineKeyboardMarkup | None:
    """Build Prev / Page / Next buttons when results span multiple pages."""
    if offset <= 0 and not has_more:
        return None

    page_num = (offset // max(1, limit)) + 1
    buttons: list[InlineKeyboardButton] = []

    if offset > 0:
        prev_offset = max(0, offset - limit)
        buttons.append(
            InlineKeyboardButton(
                text=msg.BTN_PREV,
                callback_data=PageCallback(
                    resource=resource,
                    offset=prev_offset,
                    limit=limit,
                ).pack(),
            )
        )

    buttons.append(
        InlineKeyboardButton(
            text=msg.BTN_PAGE.format(page_num=page_num),
            callback_data="pg_noop",
        )
    )

    if has_more:
        buttons.append(
            InlineKeyboardButton(
                text=msg.BTN_NEXT,
                callback_data=PageCallback(
                    resource=resource,
                    offset=offset + limit,
                    limit=limit,
                ).pack(),
            )
        )

    return InlineKeyboardMarkup(inline_keyboard=[buttons])
