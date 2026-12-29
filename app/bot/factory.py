from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.customer.agent import CustomerAgent
from app.agents.state.checkpointer import get_checkpointer
from app.bot.handlers import admin, catalog, common, errors, payment
from app.bot.middlewares.auth import AuthMiddleware
from app.core.config import get_settings
from app.services.llm_client import LiteLLMClient


def create_bot(token: str) -> Bot:
    """Create configured aiogram Bot instance."""
    return Bot(
        token=token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )


def create_dispatcher(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    customer_agent: CustomerAgent | None = None,
) -> Dispatcher:
    """Create Dispatcher with authentication middleware and active routers."""
    dispatcher = Dispatcher()

    resolved_agent = customer_agent or CustomerAgent(
        llm_client=LiteLLMClient(get_settings()),
        checkpointer=get_checkpointer(),
    )

    # Outer middleware runs BEFORE filters so HasPermissionFilter receives `auth`.
    auth_middleware = AuthMiddleware(session_factory, customer_agent=resolved_agent)
    dispatcher.message.outer_middleware(auth_middleware)
    dispatcher.callback_query.outer_middleware(auth_middleware)

    # Specific routers (admin, catalog, payment) go before common's catch-all fallback handler.
    dispatcher.include_router(errors.router)
    dispatcher.include_router(admin.router)
    dispatcher.include_router(catalog.router)
    dispatcher.include_router(payment.router)
    dispatcher.include_router(common.router)
    return dispatcher
