from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import AsyncMock

from aiogram.types import Update
from langgraph.checkpoint.memory import MemorySaver
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.customer.agent import CustomerAgent
from app.bot.factory import create_dispatcher
from app.bot.keyboards.browse import CatNavCallback, OrderProdCallback, ProdNavCallback
from app.models.enums import CategoryArgDataType
from app.repositories.category_repository import CategoryRepository
from app.repositories.order_repository import OrderRepository
from app.repositories.product_repository import ProductRepository
from app.repositories.user_repository import UserRepository
from app.schemas.catalog import CategoryArgCreate, CategoryCreate, ProductCreate
from app.services.auth_service import AuthService
from app.services.catalog_service import CatalogService
from app.services.llm_client import LLMResponse
from app.services.order_service import OrderService
from app.tools.customer.registry import CustomerToolExecutor


async def test_get_attribute_values_returns_distinct_in_stock_values(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        auth_s = AuthService(UserRepository(session))
        await auth_s.ensure_owner_exists(740001)
        owner = await auth_s.authenticate_telegram_user(telegram_id=740001, firstname="Owner")
        buyer = await auth_s.authenticate_telegram_user(telegram_id=740002, firstname="Buyer")
        cat_repo = CategoryRepository(session)
        prod_repo = ProductRepository(session)
        cat_s = CatalogService(cat_repo, prod_repo)
        root = await cat_s.add_category(owner, CategoryCreate(name="Electronics"))
        phones = await cat_s.add_category(owner, CategoryCreate(name="Phones", parent_id=root.id))
        await cat_s.add_category_attribute(
            owner,
            CategoryArgCreate(
                category_id=phones.id,
                arg_name="brand",
                data_type=CategoryArgDataType.STRING,
                is_filterable=True,
            ),
        )
        await cat_s.create_product(
            owner,
            ProductCreate(
                category_id=phones.id,
                name="Galaxy S24",
                price=Decimal("50000000"),
                inventory=4,
                attributes={"brand": "Samsung"},
            ),
        )
        await cat_s.create_product(
            owner,
            ProductCreate(
                category_id=phones.id,
                name="iPhone 16",
                price=Decimal("90000000"),
                inventory=3,
                attributes={"brand": "Apple"},
            ),
        )
        # Out-of-stock brand excluded when in_stock_only=True
        await cat_s.create_product(
            owner,
            ProductCreate(
                category_id=phones.id,
                name="Pixel 9",
                price=Decimal("70000000"),
                inventory=0,
                attributes={"brand": "Google"},
            ),
        )

        executor = CustomerToolExecutor(
            auth=buyer,
            auth_service=auth_s,
            catalog_service=cat_s,
            order_service=OrderService(OrderRepository(session), prod_repo),
        )
        in_stock = await executor.execute(
            "get_attribute_values",
            {"arg_name": "brand", "category_id": root.id, "in_stock_only": True},
        )
        assert in_stock.payload["values"] == ["Apple", "Samsung"]

        all_vals = await executor.execute(
            "get_attribute_values",
            {"arg_name": "brand", "category_id": root.id, "in_stock_only": False},
        )
        assert all_vals.payload["values"] == ["Apple", "Google", "Samsung"]


async def test_button_browsing_updates_current_view_and_orders_handoff_to_ai(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        auth_s = AuthService(UserRepository(session))
        await auth_s.ensure_owner_exists(750001)
        owner = await auth_s.authenticate_telegram_user(telegram_id=750001, firstname="Owner")
        cat_s = CatalogService(CategoryRepository(session), ProductRepository(session))
        root = await cat_s.add_category(owner, CategoryCreate(name="Tech"))
        phones = await cat_s.add_category(owner, CategoryCreate(name="Phones", parent_id=root.id))
        prod = await cat_s.create_product(
            owner,
            ProductCreate(
                category_id=phones.id,
                name="Samsung S24 Ultra",
                price=Decimal("89000000"),
                inventory=5,
            ),
        )
        await session.commit()

    captured_prompts: list[str] = []

    class _FakeLLM:
        async def complete(self, *, messages, tools=None):  # type: ignore[no-untyped-def]
            captured_prompts.append(messages[0]["content"])
            return LLMResponse(content="Sure! How many units and what is your address and phone?")

    checkpointer = MemorySaver()
    agent = CustomerAgent(llm_client=_FakeLLM(), checkpointer=checkpointer)
    dispatcher = create_dispatcher(session_factory, customer_agent=agent)

    edited: list[tuple[str, object]] = []
    sent: list[str] = []

    async def _fake_bot_call(method: object, **_kwargs: object) -> bool:
        name = method.__class__.__name__
        text = getattr(method, "text", None)
        if name == "EditMessageText" and text:
            edited.append((text, getattr(method, "reply_markup", None)))
        elif text:
            sent.append(text)
        return True

    fake_bot = AsyncMock()
    fake_bot.id = 1
    fake_bot.side_effect = _fake_bot_call

    def _cb(update_id: int, data: str) -> Update:
        return Update.model_validate(
            {
                "update_id": update_id,
                "callback_query": {
                    "id": f"cb_{update_id}",
                    "from": {"id": 750099, "is_bot": False, "first_name": "Buyer"},
                    "chat_instance": "inst_b",
                    "data": data,
                    "message": {
                        "message_id": 10,
                        "date": int(datetime.now(UTC).timestamp()),
                        "chat": {"id": 750099, "type": "private"},
                        "text": "Browse",
                    },
                },
            },
            context={"bot": fake_bot},
        )

    try:
        # 1. Open parent category -> shows child + "View all" button, sets current_view
        await dispatcher.feed_update(
            fake_bot, _cb(1, CatNavCallback(category_id=root.id, mode="open").pack())
        )
        state = await agent.get_state_values(750099)
        assert state["current_view"]["type"] == "category_list"
        assert state["current_view"]["category_id"] == root.id

        # 1b. Open leaf category -> Back button points to parent (root.id), NOT phones.id!
        await dispatcher.feed_update(
            fake_bot, _cb(11, CatNavCallback(category_id=phones.id, mode="open").pack())
        )
        leaf_kb = edited[-1][1]
        assert leaf_kb is not None
        back_btn_data = leaf_kb.inline_keyboard[-1][0].callback_data  # type: ignore[attr-defined]
        assert back_btn_data == CatNavCallback(category_id=root.id, mode="open").pack()

        # 2. Tap "View all" -> shows product buttons (Name — Price)
        await dispatcher.feed_update(
            fake_bot, _cb(2, CatNavCallback(category_id=root.id, mode="all").pack())
        )
        state = await agent.get_state_values(750099)
        assert state["current_view"]["type"] == "product_list"
        kb = edited[-1][1]
        assert kb is not None
        assert "89,000,000" in kb.inline_keyboard[0][0].text  # type: ignore[attr-defined]

        # 3. Tap product button -> shows extended details + updates current_view
        await dispatcher.feed_update(
            fake_bot, _cb(3, ProdNavCallback(product_id=prod.id).pack())
        )
        assert "Samsung S24 Ultra" in edited[-1][0]
        state = await agent.get_state_values(750099)
        assert state["current_view"]["type"] == "product_detail"
        assert state["current_view"]["product_id"] == prod.id

        # 4. Tap "Order this product" -> hands off to Customer AI Agent with current_view
        await dispatcher.feed_update(
            fake_bot, _cb(4, OrderProdCallback(product_id=prod.id).pack())
        )
        assert any("How many units" in s for s in sent)
        assert "Samsung S24 Ultra" in captured_prompts[-1]
        assert "product_detail" in captured_prompts[-1]
    finally:
        for router in list(dispatcher.sub_routers):
            router._parent_router = None  # noqa: SLF001
        dispatcher.sub_routers.clear()
