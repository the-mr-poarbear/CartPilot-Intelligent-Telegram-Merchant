"""Standalone local polling entrypoint: ``python -m app.bot.polling``."""

import asyncio
import logging

from app.agents.state.checkpointer import close_checkpointer, init_checkpointer
from app.bot.commands import sync_all_bot_commands
from app.bot.factory import create_bot, create_dispatcher
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.database.session import dispose_database, get_session_factory, init_database
from app.main import bootstrap_owner

logger = logging.getLogger(__name__)


async def main() -> None:
    settings = get_settings()
    configure_logging(level=settings.log_level, json_format=settings.is_production)

    if not settings.has_bot_token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN must be set to start polling.")

    init_database(settings)
    await init_checkpointer(settings)
    bot = create_bot(settings.telegram_bot_token)
    dispatcher = create_dispatcher(get_session_factory())

    try:
        await bootstrap_owner(settings)
        await sync_all_bot_commands(bot, get_session_factory())
        await bot.delete_webhook(drop_pending_updates=False)
        logger.info("CartPilot polling started")
        await dispatcher.start_polling(bot)
    finally:
        await bot.session.close()
        await close_checkpointer()
        await dispose_database()


if __name__ == "__main__":
    asyncio.run(main())
