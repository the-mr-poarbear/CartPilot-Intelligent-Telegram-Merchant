from datetime import UTC, datetime
from unittest.mock import AsyncMock

from aiogram.types import Update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bot import messages as msg
from app.repositories.user_repository import UserRepository
from app.services.auth_service import AuthService


async def test_catalog_slash_commands_end_to_end(
    session_factory: async_sessionmaker[AsyncSession],
    bot_dispatcher,  # type: ignore[no-untyped-def]
) -> None:
    async with session_factory() as session:
        service = AuthService(UserRepository(session))
        await service.ensure_owner_exists(950001)
        await session.commit()

    dispatcher = bot_dispatcher
    sent_texts: list[str] = []
    sent_markups: list[object] = []

    async def _fake_bot_call(method: object, **_kwargs: object) -> bool:
        text = getattr(method, "text", None)
        if text is not None:
            sent_texts.append(text)
            sent_markups.append(getattr(method, "reply_markup", None))
        return True

    fake_bot = AsyncMock()
    fake_bot.id = 1
    fake_bot.side_effect = _fake_bot_call

    def _msg(update_id: int, user_id: int, text: str) -> Update:
        return Update.model_validate(
            {
                "update_id": update_id,
                "message": {
                    "message_id": update_id,
                    "date": int(datetime.now(UTC).timestamp()),
                    "chat": {"id": user_id, "type": "private"},
                    "from": {"id": user_id, "is_bot": False, "first_name": "Tester"},
                    "text": text,
                },
            },
            context={"bot": fake_bot},
        )

    # Customer denied on /addcategory
    await dispatcher.feed_update(fake_bot, _msg(1, 950099, "/addcategory Hacks"))
    assert sent_texts[-1] == msg.PERMISSION_DENIED

    # Owner creates category -> attribute -> product -> adjusts stock -> archives
    await dispatcher.feed_update(fake_bot, _msg(2, 950001, "/addcategory Audio | Headphones"))
    assert sent_texts[-1] == msg.CATEGORY_CREATED.format(category_id=1, name="Audio")
    assert "Audio" in sent_texts[-1]

    await dispatcher.feed_update(
        fake_bot, _msg(3, 950001, "/addattr 1 | wireless | boolean | true | true")
    )
    assert sent_texts[-1] == msg.ATTR_CREATED.format(
        arg_name="wireless", data_type="boolean", category_id=1
    )

    await dispatcher.feed_update(
        fake_bot,
        _msg(4, 950001, "/addproduct 1 | Pilot Buds | 2500000 | 10 | ANC earbuds | wireless=true"),
    )
    assert sent_texts[-1].startswith(msg.PRODUCT_CREATED_PREFIX)
    assert "Pilot Buds" in sent_texts[-1]

    # Customer can browse /categories, /category, /products, /product
    await dispatcher.feed_update(fake_bot, _msg(5, 950099, "/categories"))
    cat_buttons = [btn.text for row in sent_markups[-1].inline_keyboard for btn in row]  # type: ignore[union-attr]
    assert any("Audio" in label for label in cat_buttons)

    await dispatcher.feed_update(fake_bot, _msg(6, 950099, "/category 1"))
    assert "wireless" in sent_texts[-1]

    await dispatcher.feed_update(fake_bot, _msg(7, 950099, "/products pilot"))
    prod_buttons = [btn.text for row in sent_markups[-1].inline_keyboard for btn in row]  # type: ignore[union-attr]
    assert any("Pilot Buds" in label for label in prod_buttons)

    await dispatcher.feed_update(fake_bot, _msg(8, 950099, "/product 1"))
    assert "2,500,000" in sent_texts[-1]
    assert "wireless" in sent_texts[-1]

    # Owner updates inventory and archives product
    await dispatcher.feed_update(fake_bot, _msg(9, 950001, "/setstock 1 increase 5"))
    assert "15" in sent_texts[-1]

    await dispatcher.feed_update(fake_bot, _msg(10, 950001, "/archiveproduct 1"))
    assert sent_texts[-1] == msg.PRODUCT_ARCHIVED.format(product_id=1, name="Pilot Buds")

    # Customer can no longer see archived product
    await dispatcher.feed_update(fake_bot, _msg(11, 950099, "/product 1"))
    assert "not found" in sent_texts[-1].lower()
