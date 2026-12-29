import logging
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject
from aiogram.types import User as TgUser
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.customer.agent import CustomerAgent
from app.core.exceptions import AuthenticationError
from app.repositories.category_repository import CategoryRepository
from app.repositories.order_repository import OrderRepository
from app.repositories.product_repository import ProductRepository
from app.repositories.user_repository import UserRepository
from app.services.auth_service import AuthService
from app.services.catalog_service import CatalogService
from app.services.order_service import OrderService

logger = logging.getLogger(__name__)


class AuthMiddleware(BaseMiddleware):
    """Authenticate every incoming Telegram update using numeric ``from_user.id``.

    Provides ``session``, ``auth_service``, and ``auth`` (``AuthContext``) to
    downstream filters and handlers, and manages commit/rollback per update.
    """

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        customer_agent: CustomerAgent | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._customer_agent = customer_agent

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        tg_user: TgUser | None = getattr(event, "from_user", None)
        if tg_user is None or tg_user.is_bot:
            return await handler(event, data)

        async with self._session_factory() as session:
            auth_service = AuthService(UserRepository(session))
            try:
                auth_context = await auth_service.authenticate_telegram_user(
                    telegram_id=tg_user.id,
                    username=tg_user.username,
                    firstname=tg_user.first_name or "",
                    lastname=tg_user.last_name,
                )
            except AuthenticationError as exc:
                await session.rollback()
                await self._notify_auth_error(event, exc.message)
                return None

            product_repo = ProductRepository(session)
            data["session"] = session
            data["auth_service"] = auth_service
            data["catalog_service"] = CatalogService(CategoryRepository(session), product_repo)
            data["order_service"] = OrderService(OrderRepository(session), product_repo)
            data["customer_agent"] = self._customer_agent
            data["auth"] = auth_context

            try:
                result = await handler(event, data)
                await session.commit()
                return result
            except Exception:
                await session.rollback()
                raise

    @staticmethod
    async def _notify_auth_error(event: TelegramObject, message: str) -> None:
        if isinstance(event, Message):
            await event.answer(message)
        elif isinstance(event, CallbackQuery):
            await event.answer(message, show_alert=True)
