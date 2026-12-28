import logging

from aiogram import Router
from aiogram.types import CallbackQuery, ErrorEvent, Message

from app.core.exceptions import CartPilotError

logger = logging.getLogger(__name__)
router = Router(name="errors")


@router.error()
async def global_error_handler(event: ErrorEvent) -> bool:
    """Handle uncaught exceptions in Telegram handlers safely."""
    exc = event.exception
    if isinstance(exc, CartPilotError):
        logger.warning("Domain error in Telegram update", extra={"error_code": exc.error_code})
        user_message = exc.message
    else:
        logger.exception("Unhandled error in Telegram update", exc_info=exc)
        user_message = "Something went wrong while processing your request. Please try again."

    update = event.update
    if isinstance(update.message, Message):
        await update.message.answer(user_message)
    elif isinstance(update.callback_query, CallbackQuery):
        await update.callback_query.answer(user_message, show_alert=True)
    return True
