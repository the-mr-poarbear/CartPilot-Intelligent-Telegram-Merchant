import io
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import AsyncMock

from aiogram.types import Update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bot import messages as msg
from app.bot.chat_mode import staff_chat_modes
from app.bot.handlers.catalog_io import _pending_csv_imports
from app.bot.keyboards.catalog_io import CsvImportArmCallback, CsvImportConfirmCallback
from app.repositories.category_repository import CategoryRepository
from app.repositories.product_repository import ProductRepository
from app.repositories.user_repository import UserRepository
from app.services.auth_service import AuthService
from app.services.batch_import_service import detect_csv_table
from app.services.catalog_service import CatalogService


def test_detect_csv_table_on_real_seed_files() -> None:
    seed_dir = Path("data/seed")
    assert detect_csv_table((seed_dir / "categories.csv").read_bytes()) == "categories"
    assert detect_csv_table((seed_dir / "category_attributes.csv").read_bytes()) == "attrs"
    assert detect_csv_table((seed_dir / "products.csv").read_bytes()) == "products"
    assert detect_csv_table(b"foo,bar\n1,2\n") is None


async def test_admin_csv_arm_then_upload_and_direct_autodetect(
    session_factory: async_sessionmaker[AsyncSession],
    bot_dispatcher,  # type: ignore[no-untyped-def]
) -> None:
    async with session_factory() as session:
        auth_s = AuthService(UserRepository(session))
        await auth_s.ensure_owner_exists(990001)
        await auth_s.authenticate_telegram_user(telegram_id=990099, firstname="Cust")
        await session.commit()

    csv_bytes = "id,name,description,parent_id\n,Audio,Headphones,\n".encode("utf-8-sig")
    sent_texts: list[str] = []
    callback_answers: list[str] = []

    async def _fake_bot_call(method: object, **_kwargs: object) -> bool:
        text = getattr(method, "text", None)
        if text is not None:
            sent_texts.append(text)
        if method.__class__.__name__ == "AnswerCallbackQuery":
            callback_answers.append(getattr(method, "text", "") or "")
        return True

    async def _fake_download(_file: object, destination: io.BytesIO) -> None:
        destination.write(csv_bytes)

    fake_bot = AsyncMock()
    fake_bot.id = 1
    fake_bot.side_effect = _fake_bot_call
    fake_bot.download.side_effect = _fake_download

    doc_payload = {
        "file_id": "csv_file_1",
        "file_unique_id": "uniq_csv_1",
        "file_name": "categories.csv",
        "mime_type": "text/csv",
        "file_size": len(csv_bytes),
    }

    def _csv_msg(update_id: int, user_id: int) -> Update:
        return Update.model_validate(
            {
                "update_id": update_id,
                "message": {
                    "message_id": update_id,
                    "date": int(datetime.now(UTC).timestamp()),
                    "chat": {"id": user_id, "type": "private"},
                    "from": {"id": user_id, "is_bot": False, "first_name": "User"},
                    "document": doc_payload,
                },
            },
            context={"bot": fake_bot},
        )

    staff_chat_modes.pop(990001, None)
    _pending_csv_imports.pop(990001, None)

    try:
        # 1. Customer uploading categories.csv is NOT handled as admin CSV import
        await bot_dispatcher.feed_update(fake_bot, _csv_msg(1, 990099))
        assert sent_texts[-1] == msg.RECEIPT_NO_AWAITING_ORDERS.format(kind_label="file")

        # 2. Direct uncaptioned upload by owner -> auto-detects Categories and asks to confirm
        await bot_dispatcher.feed_update(fake_bot, _csv_msg(2, 990001))
        assert sent_texts[-1] == msg.CSV_DETECTED_PROMPT.format(
            label=msg.CSV_TABLE_LABELS["categories"]
        )

        # 3. Owner confirms import button
        confirm_cb = Update.model_validate(
            {
                "update_id": 3,
                "callback_query": {
                    "id": "cb_csv_go",
                    "from": {"id": 990001, "is_bot": False, "first_name": "Owner"},
                    "chat_instance": "inst_csv",
                    "data": CsvImportConfirmCallback(table="categories").pack(),
                    "message": {
                        "message_id": 10,
                        "date": int(datetime.now(UTC).timestamp()),
                        "chat": {"id": 990001, "type": "private"},
                        "text": "Confirm?",
                        "reply_to_message": {
                            "message_id": 2,
                            "date": int(datetime.now(UTC).timestamp()),
                            "chat": {"id": 990001, "type": "private"},
                            "document": doc_payload,
                        },
                    },
                },
            },
            context={"bot": fake_bot},
        )
        await bot_dispatcher.feed_update(fake_bot, confirm_cb)
        assert callback_answers[-1] == msg.CSV_IMPORT_FINISHED_TOAST.format(
            label=msg.CSV_TABLE_LABELS["categories"]
        )

        # 4. Arm flow: tap Categories button -> next uncaptioned CSV imports immediately
        arm_cb = Update.model_validate(
            {
                "update_id": 4,
                "callback_query": {
                    "id": "cb_csv_arm",
                    "from": {"id": 990001, "is_bot": False, "first_name": "Owner"},
                    "chat_instance": "inst_csv",
                    "data": CsvImportArmCallback(table="categories").pack(),
                    "message": {
                        "message_id": 11,
                        "date": int(datetime.now(UTC).timestamp()),
                        "chat": {"id": 990001, "type": "private"},
                        "text": "Choose table",
                    },
                },
            },
            context={"bot": fake_bot},
        )
        await bot_dispatcher.feed_update(fake_bot, arm_cb)
        assert callback_answers[-1] == msg.CSV_IMPORT_ARMED_TOAST.format(
            label=msg.CSV_TABLE_LABELS["categories"]
        )

        await bot_dispatcher.feed_update(fake_bot, _csv_msg(5, 990001))
        assert msg.CSV_REPORT_HEADER.format(label="Categories Import") in sent_texts[-1]
        assert msg.CSV_REPORT_COUNTS.format(created=1, updated=0, failed=0) in sent_texts[-1]

        async with session_factory() as session:
            cat_s = CatalogService(CategoryRepository(session), ProductRepository(session))
            cats = await cat_s.get_categories()
            assert len(cats) == 2
    finally:
        _pending_csv_imports.pop(990001, None)
        staff_chat_modes.pop(990001, None)
