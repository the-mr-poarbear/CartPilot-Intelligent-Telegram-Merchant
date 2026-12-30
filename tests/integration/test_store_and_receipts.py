from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import AsyncMock

import pytest
from aiogram.types import Update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bot import messages as msg
from app.bot.keyboards.payment import PaymentReceiptConfirmCallback
from app.core.exceptions import AuthorizationError
from app.models.enums import UserRole
from app.repositories.category_repository import CategoryRepository
from app.repositories.order_repository import OrderRepository
from app.repositories.payment_repository import PaymentRepository
from app.repositories.product_repository import ProductRepository
from app.repositories.store_repository import StoreSettingsRepository
from app.repositories.user_repository import UserRepository
from app.schemas.catalog import CategoryCreate, ProductCreate
from app.schemas.order import OrderCreate, OrderItemInput
from app.schemas.payment import PaymentAttachmentType, PaymentSubmitInput
from app.schemas.store import StorePaymentInfoUpdate
from app.services.auth_service import AuthService
from app.services.catalog_service import CatalogService
from app.services.order_service import OrderService
from app.services.payment_service import PaymentService
from app.services.store_service import StoreService
from app.tools.customer.registry import CustomerToolExecutor

_SAMPLE_PERSIAN_RECEIPT = """رسید کارت به کارت

مبلغ : ۱,۲۰۰,۰۰۰ ریال
به کارت : ۶۰۳۷۹۹۷xxxx۶۳۲۶۹
متعلق به : نام نامخانوادگی
تاریخ : ۱۴۰۵/۰۷/۳۰  ۲۰:۵۰
از کارت : ۶۰۳۷۹۹۱۷xxxx۵۱۶۶
شماره پیگیری : ۴۵۷۱۴۶
با موفقیت انتقال یافت.

بام
https://baam.bmi.ir"""


async def test_store_payment_info_owner_only_and_used_in_tools(db_session: AsyncSession) -> None:
    auth_service = AuthService(UserRepository(db_session))
    store_service = StoreService(StoreSettingsRepository(db_session))
    cat_service = CatalogService(CategoryRepository(db_session), ProductRepository(db_session))
    order_service = OrderService(OrderRepository(db_session), ProductRepository(db_session))
    payment_service = PaymentService(PaymentRepository(db_session), OrderRepository(db_session))

    await auth_service.ensure_owner_exists(810001)
    owner = await auth_service.authenticate_telegram_user(telegram_id=810001, firstname="Owner")
    await auth_service.add_admin(owner, target_telegram_id=810002, role=UserRole.ADMIN)
    admin = await auth_service.authenticate_telegram_user(telegram_id=810002, firstname="Admin")
    customer = await auth_service.authenticate_telegram_user(telegram_id=810003, firstname="Buyer")

    payload = StorePaymentInfoUpdate(
        card_number="6037-9970-1234-5678",
        card_holder_name="CartPilot Store",
        bank_name="Bank Melli",
        iban="IR120170000000123456789012",
    )

    # Admin and customer cannot change store bank card details
    with pytest.raises(AuthorizationError):
        await store_service.update_payment_info(admin, payload)
    with pytest.raises(AuthorizationError):
        await store_service.update_payment_info(customer, payload)

    saved = await store_service.update_payment_info(owner, payload)
    assert saved.card_number == "6037-9970-1234-5678"

    cat = await cat_service.add_category(owner, CategoryCreate(name="Audio"))
    prod = await cat_service.create_product(
        owner,
        ProductCreate(category_id=cat.id, name="Mic", price=Decimal("1200000"), inventory=5),
    )

    executor = CustomerToolExecutor(
        auth=customer,
        auth_service=auth_service,
        catalog_service=cat_service,
        order_service=order_service,
        payment_service=payment_service,
        store_service=store_service,
    )

    info = await executor.execute("get_payment_instructions", {})
    assert info.payload["is_configured"] is True
    assert info.payload["payment_details"]["card_number"] == "6037-9970-1234-5678"

    placed = await executor.execute(
        "place_order",
        {
            "items": [{"product_id": prod.id, "quantity": 1}],
            "address": "Tehran, Enghelab Sq.",
            "phone_number": "+989120004444",
        },
    )
    assert "6037-9970-1234-5678" in placed.payload["payment_instructions"]
    assert placed.payload["payment_details"]["card_holder_name"] == "CartPilot Store"


async def test_long_text_receipt_stored_verbatim(db_session: AsyncSession) -> None:
    auth_service = AuthService(UserRepository(db_session))
    cat_service = CatalogService(CategoryRepository(db_session), ProductRepository(db_session))
    order_service = OrderService(OrderRepository(db_session), ProductRepository(db_session))
    payment_service = PaymentService(PaymentRepository(db_session), OrderRepository(db_session))

    await auth_service.ensure_owner_exists(820001)
    owner = await auth_service.authenticate_telegram_user(telegram_id=820001, firstname="Owner")
    buyer = await auth_service.authenticate_telegram_user(telegram_id=820002, firstname="Buyer")
    cat = await cat_service.add_category(owner, CategoryCreate(name="Audio"))
    prod = await cat_service.create_product(
        owner,
        ProductCreate(category_id=cat.id, name="Speaker", price=Decimal("120000"), inventory=3),
    )
    order = await order_service.place_order(
        buyer,
        OrderCreate(
            items=[OrderItemInput(product_id=prod.id, quantity=1)],
            address="Tehran, St. 1",
            phone_number="+989120005555",
        ),
    )

    long_receipt = _SAMPLE_PERSIAN_RECEIPT + "\n" + ("توضیحات بانکی " * 50)
    assert len(long_receipt) > 512

    payment = await payment_service.submit_payment_proof(
        buyer,
        PaymentSubmitInput(
            order_id=order.id,
            attachment=long_receipt,
            attachment_type=PaymentAttachmentType.TEXT,
        ),
    )
    assert payment.attachments[0].attachment == long_receipt.strip()


async def test_verbatim_receipt_tool_copies_exact_raw_user_text(db_session: AsyncSession) -> None:
    auth_service = AuthService(UserRepository(db_session))
    cat_service = CatalogService(CategoryRepository(db_session), ProductRepository(db_session))
    order_service = OrderService(OrderRepository(db_session), ProductRepository(db_session))
    payment_service = PaymentService(PaymentRepository(db_session), OrderRepository(db_session))

    await auth_service.ensure_owner_exists(840001)
    owner = await auth_service.authenticate_telegram_user(telegram_id=840001, firstname="Owner")
    buyer = await auth_service.authenticate_telegram_user(telegram_id=840002, firstname="Buyer")
    cat = await cat_service.add_category(owner, CategoryCreate(name="Audio"))
    prod = await cat_service.create_product(
        owner,
        ProductCreate(category_id=cat.id, name="Amp", price=Decimal("500000"), inventory=2),
    )
    order = await order_service.place_order(
        buyer,
        OrderCreate(
            items=[OrderItemInput(product_id=prod.id, quantity=1)],
            address="Tehran, St. 8",
            phone_number="+989120007777",
        ),
    )

    unusual_bank_receipt = "واریز انجام شد\nکد پیگیری غیرمعمول: ۹۹۸۸۷۷۶۶\nبانک جدید تست"
    executor = CustomerToolExecutor(
        auth=buyer,
        auth_service=auth_service,
        catalog_service=cat_service,
        order_service=order_service,
        payment_service=payment_service,
        raw_user_text=unusual_bank_receipt,
    )
    # Even if LLM tried to pass a rewritten/shortened attachment, backend stores raw_user_text!
    result = await executor.execute(
        "submit_payment_proof",
        {
            "order_id": order.id,
            "attachment": "rewritten by llm 99887766",
            "attachment_type": "text",
            "use_verbatim_message": True,
        },
    )
    assert result.payload["payment"]["attachments"][0]["attachment"] == unusual_bank_receipt


async def test_untagged_persian_text_receipt_prompts_then_forwards_verbatim(
    session_factory: async_sessionmaker[AsyncSession],
    bot_dispatcher,  # type: ignore[no-untyped-def]
) -> None:
    async with session_factory() as session:
        auth_s = AuthService(UserRepository(session))
        await auth_s.ensure_owner_exists(830001)
        owner = await auth_s.authenticate_telegram_user(telegram_id=830001, firstname="Owner")
        buyer = await auth_s.authenticate_telegram_user(telegram_id=830099, firstname="Buyer")
        cat_s = CatalogService(CategoryRepository(session), ProductRepository(session))
        cat = await cat_s.add_category(owner, CategoryCreate(name="Audio"))
        prod = await cat_s.create_product(
            owner,
            ProductCreate(category_id=cat.id, name="DAC", price=Decimal("120000"), inventory=2),
        )
        order_s = OrderService(OrderRepository(session), ProductRepository(session))
        order = await order_s.place_order(
            buyer,
            OrderCreate(
                items=[OrderItemInput(product_id=prod.id, quantity=1)],
                address="Tehran, St. 3",
                phone_number="+989120006666",
            ),
        )
        await session.commit()

    sent_texts: list[str] = []
    admin_notifications: list[str] = []

    async def _fake_bot_call(method: object, **_kwargs: object) -> bool:
        text = getattr(method, "text", None)
        if text is not None:
            sent_texts.append(text)
        return True

    async def _fake_send_message(**kwargs: object) -> bool:
        text = kwargs.get("text")
        if isinstance(text, str):
            admin_notifications.append(text)
        return True

    fake_bot = AsyncMock()
    fake_bot.id = 1
    fake_bot.side_effect = _fake_bot_call
    fake_bot.send_message.side_effect = _fake_send_message

    # Buyer pastes Persian card-to-card receipt with NO /pay command
    receipt_msg = Update.model_validate(
        {
            "update_id": 1,
            "message": {
                "message_id": 10,
                "date": int(datetime.now(UTC).timestamp()),
                "chat": {"id": 830099, "type": "private"},
                "from": {"id": 830099, "is_bot": False, "first_name": "Buyer"},
                "text": _SAMPLE_PERSIAN_RECEIPT,
            },
        },
        context={"bot": fake_bot},
    )
    await bot_dispatcher.feed_update(fake_bot, receipt_msg)
    assert f"#{order.id}" in sent_texts[-1]
    assert sent_texts[-1] == msg.RECEIPT_CONFIRM_SINGLE.format(
        order_id=order.id,
        total="120,000",
    )
    assert admin_notifications == []

    # Buyer confirms -> forwarded verbatim inside <pre> block to owner
    confirm_cb = Update.model_validate(
        {
            "update_id": 2,
            "callback_query": {
                "id": "cb_persian",
                "from": {"id": 830099, "is_bot": False, "first_name": "Buyer"},
                "chat_instance": "inst_3",
                "data": PaymentReceiptConfirmCallback(order_id=order.id).pack(),
                "message": {
                    "message_id": 11,
                    "date": int(datetime.now(UTC).timestamp()),
                    "chat": {"id": 830099, "type": "private"},
                    "text": "Confirm?",
                    "reply_to_message": {
                        "message_id": 10,
                        "date": int(datetime.now(UTC).timestamp()),
                        "chat": {"id": 830099, "type": "private"},
                        "text": _SAMPLE_PERSIAN_RECEIPT,
                    },
                },
            },
        },
        context={"bot": fake_bot},
    )
    await bot_dispatcher.feed_update(fake_bot, confirm_cb)
    assert len(admin_notifications) == 1
    assert f"<pre>{_SAMPLE_PERSIAN_RECEIPT}</pre>" in admin_notifications[0]
