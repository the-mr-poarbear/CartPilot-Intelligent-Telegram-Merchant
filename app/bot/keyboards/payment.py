from typing import Literal

from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.bot import messages as msg
from app.schemas.order import OrderRead


class PaymentVerifyCallback(CallbackData, prefix="pay_verify"):
    """Structured callback payload for explicit admin payment verification buttons."""

    payment_id: int
    action: Literal["approve", "reject"]


class PaymentReceiptConfirmCallback(CallbackData, prefix="pay_confirm"):
    """Customer confirmation payload for an untagged photo/document receipt.

    ``order_id == 0`` represents cancelling the submission.
    """

    order_id: int


def build_payment_verification_keyboard(payment_id: int) -> InlineKeyboardMarkup:
    """Build Approve / Reject inline buttons for a pending payment."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=msg.BTN_APPROVE_PAYMENT,
                    callback_data=PaymentVerifyCallback(
                        payment_id=payment_id,
                        action="approve",
                    ).pack(),
                ),
                InlineKeyboardButton(
                    text=msg.BTN_REJECT_PAYMENT,
                    callback_data=PaymentVerifyCallback(
                        payment_id=payment_id,
                        action="reject",
                    ).pack(),
                ),
            ]
        ]
    )


def build_receipt_confirm_keyboard(orders: list[OrderRead]) -> InlineKeyboardMarkup:
    """Build confirmation buttons letting the customer attach a photo/file to an order."""
    rows: list[list[InlineKeyboardButton]] = []
    for order in orders:
        total = (
            f"{order.total_cost:,.0f}"
            if order.total_cost == int(order.total_cost)
            else f"{order.total_cost:,.2f}"
        )
        rows.append(
            [
                InlineKeyboardButton(
                    text=msg.BTN_ORDER_CONFIRM.format(order_id=order.id, total=total),
                    callback_data=PaymentReceiptConfirmCallback(order_id=order.id).pack(),
                )
            ]
        )
    rows.append(
        [
            InlineKeyboardButton(
                text=msg.BTN_CANCEL,
                callback_data=PaymentReceiptConfirmCallback(order_id=0).pack(),
            )
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)
