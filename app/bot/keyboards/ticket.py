from typing import Literal

from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.bot import messages as msg
from app.models.enums import TicketStatus


class TicketActionCallback(CallbackData, prefix="tkt"):
    """Structured callback payload for staff ticket actions."""

    ticket_id: int
    action: Literal["assign", "resolve"]


def build_ticket_keyboard(ticket_id: int, status: TicketStatus) -> InlineKeyboardMarkup | None:
    """Build Assign / Resolve inline buttons based on ticket status."""
    if status == TicketStatus.RESOLVED:
        return None

    buttons: list[InlineKeyboardButton] = []
    if status == TicketStatus.OPEN:
        buttons.append(
            InlineKeyboardButton(
                text=msg.BTN_ASSIGN_TICKET,
                callback_data=TicketActionCallback(ticket_id=ticket_id, action="assign").pack(),
            )
        )
    buttons.append(
        InlineKeyboardButton(
            text=msg.BTN_RESOLVE_TICKET,
            callback_data=TicketActionCallback(ticket_id=ticket_id, action="resolve").pack(),
        )
    )
    return InlineKeyboardMarkup(inline_keyboard=[buttons])
