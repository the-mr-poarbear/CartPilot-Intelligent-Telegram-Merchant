import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from aiogram import Bot, Dispatcher
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.agents.state.checkpointer import close_checkpointer, init_checkpointer
from app.api.routes import health, webhook
from app.bot.commands import sync_all_bot_commands
from app.bot.factory import create_bot, create_dispatcher
from app.core.config import Settings, get_settings
from app.core.exceptions import CartPilotError
from app.core.logging import configure_logging
from app.database.session import dispose_database, get_session_factory, init_database
from app.repositories.user_repository import UserRepository
from app.services.auth_service import AuthService

logger = logging.getLogger(__name__)


async def bootstrap_owner(settings: Settings) -> None:
    """Ensure the configured initial owner account exists in the database."""
    if settings.owner_telegram_id is None:
        logger.warning("OWNER_TELEGRAM_ID is not configured; skipping owner bootstrap")
        return

    session_factory = get_session_factory()
    async with session_factory() as session:
        auth_service = AuthService(UserRepository(session))
        await auth_service.ensure_owner_exists(settings.owner_telegram_id)
        await session.commit()


async def _start_telegram(app: FastAPI, settings: Settings) -> asyncio.Task[None] | None:
    if not settings.has_bot_token:
        logger.warning("TELEGRAM_BOT_TOKEN is not set; Telegram bot will not start")
        return None

    bot: Bot = create_bot(settings.telegram_bot_token)
    dispatcher: Dispatcher = create_dispatcher(get_session_factory())
    app.state.bot = bot
    app.state.dispatcher = dispatcher
    await sync_all_bot_commands(bot, get_session_factory())

    if settings.telegram_mode == "webhook":
        if not settings.telegram_webhook_url:
            raise ValueError("TELEGRAM_WEBHOOK_URL must be set when TELEGRAM_MODE=webhook")
        full_url = f"{settings.telegram_webhook_url.rstrip('/')}{settings.telegram_webhook_path}"
        await bot.set_webhook(
            url=full_url,
            secret_token=settings.telegram_webhook_secret,
            drop_pending_updates=False,
        )
        logger.info(
            "Telegram webhook configured", extra={"webhook_path": settings.telegram_webhook_path}
        )
        return None

    await bot.delete_webhook(drop_pending_updates=False)
    logger.info("Starting Telegram bot in polling mode")
    return asyncio.create_task(
        dispatcher.start_polling(
            bot,
            allowed_updates=dispatcher.resolve_used_update_types(),
            handle_signals=False,
        ),
        name="cartpilot-telegram-polling",
    )


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(level=settings.log_level, json_format=settings.is_production)
    init_database(settings)

    polling_task: asyncio.Task[None] | None = None
    try:
        if settings.app_env != "testing":
            await bootstrap_owner(settings)
            await init_checkpointer(settings)
            polling_task = await _start_telegram(app, settings)
        yield
    finally:
        if polling_task is not None:
            polling_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await polling_task

        bot: Bot | None = getattr(app.state, "bot", None)
        if bot is not None:
            await bot.session.close()
            app.state.bot = None
            app.state.dispatcher = None

        await close_checkpointer()
        await dispose_database()


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        description="An Intelligent Merchant for Telegram",
        version="0.1.0",
        lifespan=lifespan,
    )

    @app.exception_handler(CartPilotError)
    async def handle_domain_error(_request: Request, exc: CartPilotError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": exc.error_code, "message": exc.message},
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled API exception", exc_info=exc)
        return JSONResponse(
            status_code=500,
            content={"error": "internal_error", "message": "An unexpected error occurred."},
        )

    app.include_router(health.router)
    if settings.telegram_webhook_path == "/telegram/webhook":
        app.include_router(webhook.router)
    else:
        app.add_api_route(
            settings.telegram_webhook_path,
            webhook.telegram_webhook,
            methods=["POST"],
            include_in_schema=False,
        )

    return app


app = create_app()
