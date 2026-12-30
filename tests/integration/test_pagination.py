from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import AsyncMock

from aiogram.types import Update
from langgraph.checkpoint.memory import MemorySaver
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.customer.agent import CustomerAgent
from app.bot import messages as msg
from app.bot.factory import create_dispatcher
from app.bot.keyboards.pagination import PageCallback
from app.repositories.category_repository import CategoryRepository
from app.repositories.product_repository import ProductRepository
from app.repositories.user_repository import UserRepository
from app.schemas.catalog import CategoryCreate, ProductCreate
from app.services.auth_service import AuthService
from app.services.catalog_service import CatalogService


async def test_manual_pagination_keyboard_updates_agent_checkpoint_state(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        auth_s = AuthService(UserRepository(session))
        await auth_s.ensure_owner_exists(980001)
        owner = await auth_s.authenticate_telegram_user(telegram_id=980001, firstname="Owner")
        cat_s = CatalogService(CategoryRepository(session), ProductRepository(session))
        cat = await cat_s.add_category(owner, CategoryCreate(name="Audio"))
        for idx in range(1, 13):
            await cat_s.create_product(
                owner,
                ProductCreate(
                    category_id=cat.id,
                    name=f"Item {idx:02d}",
                    price=Decimal(str(idx * 100000)),
                    inventory=5,
                ),
            )
        await session.commit()

    checkpointer = MemorySaver()
    customer_agent = CustomerAgent(llm_client=AsyncMock(), checkpointer=checkpointer)
    dispatcher = create_dispatcher(session_factory, customer_agent=customer_agent)

    edited_texts: list[str] = []
    sent_texts: list[str] = []

    async def _fake_bot_call(method: object, **_kwargs: object) -> bool:
        name = method.__class__.__name__
        text = getattr(method, "text", None)
        if name == "EditMessageText" and text:
            edited_texts.append(text)
        elif text:
            sent_texts.append(text)
        return True

    fake_bot = AsyncMock()
    fake_bot.id = 1
    fake_bot.side_effect = _fake_bot_call

    try:
        # Page 1 via /products (page size = 10 -> 12 total -> has Next button)
        await dispatcher.feed_update(
            fake_bot,
            Update.model_validate(
                {
                    "update_id": 1,
                    "message": {
                        "message_id": 1,
                        "date": int(datetime.now(UTC).timestamp()),
                        "chat": {"id": 980099, "type": "private"},
                        "from": {"id": 980099, "is_bot": False, "first_name": "Buyer"},
                        "text": "/products",
                    },
                },
                context={"bot": fake_bot},
            ),
        )
        assert msg.PRODUCTS_PAGE_TITLE.format(page_num=1) in sent_texts[-1]
        page1_state = await customer_agent.get_state_values(980099)
        assert len(page1_state["last_search_results"]) == 10

        # Customer taps "Next ➡️" button -> offset=10, limit=10
        next_cb = Update.model_validate(
            {
                "update_id": 2,
                "callback_query": {
                    "id": "cb_pg_2",
                    "from": {"id": 980099, "is_bot": False, "first_name": "Buyer"},
                    "chat_instance": "inst_pg",
                    "data": PageCallback(resource="c_products", offset=10, limit=10).pack(),
                    "message": {
                        "message_id": 2,
                        "date": int(datetime.now(UTC).timestamp()),
                        "chat": {"id": 980099, "type": "private"},
                        "text": "Products — Page 1",
                    },
                },
            },
            context={"bot": fake_bot},
        )
        await dispatcher.feed_update(fake_bot, next_cb)
        assert msg.PRODUCTS_PAGE_TITLE.format(page_num=2) in edited_texts[-1]

        # Checkpoint state now reflects PAGE 2's 2 items (not Page 1!)
        page2_state = await customer_agent.get_state_values(980099)
        assert len(page2_state["last_search_results"]) == 2
        assert page2_state["last_pagination"]["offset"] == 10
        assert page2_state["last_pagination"]["has_more"] is False
    finally:
        for router in list(dispatcher.sub_routers):
            router._parent_router = None  # noqa: SLF001
        dispatcher.sub_routers.clear()
