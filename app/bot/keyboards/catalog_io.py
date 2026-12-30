from typing import Literal

from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.bot import messages as msg

CsvTable = Literal["categories", "attrs", "products"]
CsvChoice = Literal["categories", "attrs", "products", "cancel"]

_LABELS: dict[str, str] = msg.CSV_TABLE_LABELS


class CsvImportArmCallback(CallbackData, prefix="csv_arm"):
    """Admin taps a table button to arm the next uploaded CSV file."""

    table: CsvChoice


class CsvImportConfirmCallback(CallbackData, prefix="csv_go"):
    """Admin confirms importing an already-uploaded uncaptioned CSV file."""

    table: CsvChoice


def build_csv_import_arm_keyboard(
    suggested: CsvTable | None = None,
) -> InlineKeyboardMarkup:
    """Build buttons asking which CSV table the admin wants to upload next."""
    if suggested is not None:
        rows = [
            [
                InlineKeyboardButton(
                    text=msg.BTN_IMPORT_SUGGESTED.format(label=_LABELS[suggested]),
                    callback_data=CsvImportArmCallback(table=suggested).pack(),
                )
            ],
            [
                InlineKeyboardButton(
                    text=msg.BTN_CANCEL,
                    callback_data=CsvImportArmCallback(table="cancel").pack(),
                )
            ],
        ]
        return InlineKeyboardMarkup(inline_keyboard=rows)

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=msg.BTN_CATEGORIES,
                    callback_data=CsvImportArmCallback(table="categories").pack(),
                ),
                InlineKeyboardButton(
                    text=msg.BTN_ATTRIBUTES,
                    callback_data=CsvImportArmCallback(table="attrs").pack(),
                ),
            ],
            [
                InlineKeyboardButton(
                    text=msg.BTN_PRODUCTS,
                    callback_data=CsvImportArmCallback(table="products").pack(),
                ),
                InlineKeyboardButton(
                    text=msg.BTN_CANCEL,
                    callback_data=CsvImportArmCallback(table="cancel").pack(),
                ),
            ],
        ]
    )


def build_csv_import_confirm_keyboard(
    detected: CsvTable | None,
) -> InlineKeyboardMarkup:
    """Build confirm buttons attached directly under an uncaptioned CSV file."""
    if detected is not None:
        return InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=msg.BTN_IMPORT_AS.format(label=_LABELS[detected]),
                        callback_data=CsvImportConfirmCallback(table=detected).pack(),
                    ),
                    InlineKeyboardButton(
                        text=msg.BTN_CANCEL,
                        callback_data=CsvImportConfirmCallback(table="cancel").pack(),
                    ),
                ]
            ]
        )

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=msg.BTN_CATEGORIES,
                    callback_data=CsvImportConfirmCallback(table="categories").pack(),
                ),
                InlineKeyboardButton(
                    text=msg.BTN_ATTRIBUTES,
                    callback_data=CsvImportConfirmCallback(table="attrs").pack(),
                ),
            ],
            [
                InlineKeyboardButton(
                    text=msg.BTN_PRODUCTS,
                    callback_data=CsvImportConfirmCallback(table="products").pack(),
                ),
                InlineKeyboardButton(
                    text=msg.BTN_CANCEL,
                    callback_data=CsvImportConfirmCallback(table="cancel").pack(),
                ),
            ],
        ]
    )
