from collections.abc import AsyncIterator

import pytest
from sqlalchemy import event
from sqlalchemy.engine import Engine
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app import models  # noqa: F401 - register all models on Base.metadata
from app.bot.factory import create_dispatcher
from app.database.base import Base
from app.repositories.category_repository import CategoryRepository
from app.repositories.order_repository import OrderRepository
from app.repositories.payment_repository import PaymentRepository
from app.repositories.product_repository import ProductRepository
from app.repositories.user_repository import UserRepository
from app.services.auth_service import AuthService
from app.services.catalog_service import CatalogService
from app.services.order_service import OrderService
from app.services.payment_service import PaymentService


@event.listens_for(Engine, "connect")
def _enable_sqlite_foreign_keys(dbapi_connection: object, _connection_record: object) -> None:
    if dbapi_connection.__class__.__module__.startswith("sqlite"):
        cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


@pytest.fixture
async def db_engine() -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest.fixture
def session_factory(db_engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(
        bind=db_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )


@pytest.fixture
async def db_session(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    async with session_factory() as session:
        yield session
        await session.rollback()


@pytest.fixture
def auth_service(db_session: AsyncSession) -> AuthService:
    return AuthService(UserRepository(db_session))


@pytest.fixture
def catalog_service(db_session: AsyncSession) -> CatalogService:
    return CatalogService(CategoryRepository(db_session), ProductRepository(db_session))


@pytest.fixture
def order_service(db_session: AsyncSession) -> OrderService:
    return OrderService(OrderRepository(db_session), ProductRepository(db_session))


@pytest.fixture
def payment_service(db_session: AsyncSession) -> PaymentService:
    return PaymentService(PaymentRepository(db_session), OrderRepository(db_session))


@pytest.fixture
def bot_dispatcher(session_factory: async_sessionmaker[AsyncSession]):  # type: ignore[no-untyped-def]
    dispatcher = create_dispatcher(session_factory)
    try:
        yield dispatcher
    finally:
        # Detach module-level routers after each test so the next Dispatcher can reuse them.
        for router in list(dispatcher.sub_routers):
            router._parent_router = None  # noqa: SLF001
        dispatcher.sub_routers.clear()
