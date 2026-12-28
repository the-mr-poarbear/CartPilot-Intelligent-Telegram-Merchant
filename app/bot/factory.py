from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bot.handlers import admin, catalog, common, errors
from app.bot.middlewares.auth import AuthMiddleware


def create_bot(token: str) -> Bot:
    """Create configured aiogram Bot instance."""
    return Bot(
        token=token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )


def create_dispatcher(session_factory: async_sessionmaker[AsyncSession]) -> Dispatcher:
    """Create Dispatcher with authentication middleware and Phase 1 routers."""
    dispatcher = Dispatcher()

    # Outer middleware runs BEFORE filters so HasPermissionFilter receives `auth`.
    auth_middleware = AuthMiddleware(session_factory)
    dispatcher.message.outer_middleware(auth_middleware)
    dispatcher.callback_query.outer_middleware(auth_middleware)

    # Specific routers (admin, catalog) go before common's catch-all fallback handler.
    dispatcher.include_router(errors.router)
    dispatcher.include_router(admin.router)
    dispatcher.include_router(catalog.router)
    dispatcher.include_router(common.router)
    return dispatcher
