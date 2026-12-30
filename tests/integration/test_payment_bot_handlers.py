from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import AsyncMock

from aiogram.types import Update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bot import messages as msg
from app.bot.keyboards.payment import PaymentVerifyCallback
from app.repositories.category_repository import CategoryRepository
from app.repositories.product_repository import ProductRepository
from app.repositories.user_repository import UserRepository
from app.schemas.catalog import CategoryCreate, ProductCreate
from app.services.auth_service import AuthService
from app.services.catalog_service import CatalogService
from app.services.order_service import OrderService
from app.services.payment_service import PaymentService
from app.tools.customer.registry import CUSTOMER_TOOL_SCHEMAS, CustomerToolExecutor


async def test_payment_text_photo_and_inline_callbacks_end_to_end(
    session_factory: async_sessionmaker[AsyncSession],
    bot_dispatcher,  # type: ignore[no-untyped-def]
) -> None:
    async with session_factory() as session:
        auth_service = AuthService(UserRepository(session))
        await auth_service.ensure_owner_exists(960001)
        owner = await auth_service.authenticate_telegram_user(
            telegram_id=960001, firstname="Owner"
        )
        cat_service = CatalogService(CategoryRepository(session), ProductRepository(session))
        cat = await cat_service.add_category(owner, CategoryCreate(name="Audio"))
        await cat_service.create_product(
            owner,
            ProductCreate(
                category_id=cat.id,
                name="Headphones",
                price=Decimal("2000000"),
                inventory=5,
            ),
        )
        await session.commit()

    dispatcher = bot_dispatcher
    sent_texts: list[str] = []
    callback_answers: list[str] = []

    async def _fake_bot_call(method: object, **_kwargs: object) -> bool:
        text = getattr(method, "text", None) or getattr(method, "caption", None)
        if text is not None:
            sent_texts.append(text)
        if method.__class__.__name__ == "AnswerCallbackQuery":
            callback_answers.append(getattr(method, "text", "") or "")
        return True

    async def _fake_send_message(**kwargs: object) -> bool:
        text = kwargs.get("text")
        if isinstance(text, str):
            sent_texts.append(text)
        return True

    fake_bot = AsyncMock()
    fake_bot.id = 1
    fake_bot.side_effect = _fake_bot_call
    fake_bot.send_message.side_effect = _fake_send_message

    def _msg(update_id: int, user_id: int, text: str) -> Update:
        return Update.model_validate(
            {
                "update_id": update_id,
                "message": {
                    "message_id": update_id,
                    "date": int(datetime.now(UTC).timestamp()),
                    "chat": {"id": user_id, "type": "private"},
                    "from": {"id": user_id, "is_bot": False, "first_name": "Buyer"},
                    "text": text,
                },
            },
            context={"bot": fake_bot},
        )

    def _cb(update_id: int, user_id: int, data: str) -> Update:
        return Update.model_validate(
            {
                "update_id": update_id,
                "callback_query": {
                    "id": f"cb_{update_id}",
                    "from": {"id": user_id, "is_bot": False, "first_name": "User"},
                    "chat_instance": "inst_1",
                    "data": data,
                    "message": {
                        "message_id": 100,
                        "date": int(datetime.now(UTC).timestamp()),
                        "chat": {"id": user_id, "type": "private"},
                        "text": "Payment #1",
                    },
                },
            },
            context={"bot": fake_bot},
        )

    # Create an order directly via service for customer 960099
    async with session_factory() as session:
        from app.repositories.order_repository import OrderRepository
        from app.schemas.order import OrderCreate, OrderItemInput

        auth_s = AuthService(UserRepository(session))
        buyer = await auth_s.authenticate_telegram_user(telegram_id=960099, firstname="Buyer")
        order_s = OrderService(OrderRepository(session), ProductRepository(session))
        order = await order_s.place_order(
            buyer,
            OrderCreate(
                items=[OrderItemInput(product_id=1, quantity=1)],
                address="Tehran, St. 1",
                phone_number="+989120001234",
            ),
        )
        await session.commit()

    # Customer submits TEXT payment receipt via /pay
    await dispatcher.feed_update(fake_bot, _msg(1, 960099, f"/pay {order.id} TRK-889900"))
    assert any("TRK-889900" in t for t in sent_texts)
    assert any(
        msg.PAY_TEXT_SUBMITTED.format(order_id=order.id, payment_id=1) == t for t in sent_texts
    )

    # Customer tries to click Approve callback -> denied
    approve_data = PaymentVerifyCallback(payment_id=1, action="approve").pack()
    await dispatcher.feed_update(fake_bot, _cb(2, 960099, approve_data))
    assert callback_answers[-1] == msg.PERMISSION_DENIED

    # Owner approves via inline button callback
    await dispatcher.feed_update(fake_bot, _cb(3, 960001, approve_data))
    assert "approved" in callback_answers[-1]

    # Owner double-taps approve -> safely rejected
    await dispatcher.feed_update(fake_bot, _cb(4, 960001, approve_data))
    assert "already been processed" in callback_answers[-1]


async def test_list_my_orders_tool_and_no_verification_tools_exposed(
    auth_service: AuthService,
    catalog_service: CatalogService,
    order_service: OrderService,
    payment_service: PaymentService,
) -> None:
    assert "approve_payment" not in CUSTOMER_TOOL_SCHEMAS
    assert "reject_payment" not in CUSTOMER_TOOL_SCHEMAS
    assert "list_my_orders" in CUSTOMER_TOOL_SCHEMAS
    assert "submit_payment_proof" in CUSTOMER_TOOL_SCHEMAS

    await auth_service.ensure_owner_exists(700001)
    owner = await auth_service.authenticate_telegram_user(telegram_id=700001, firstname="Owner")
    alice = await auth_service.authenticate_telegram_user(telegram_id=700002, firstname="Alice")
    cat = await catalog_service.add_category(owner, CategoryCreate(name="Gear"))
    prod = await catalog_service.create_product(
        owner,
        ProductCreate(category_id=cat.id, name="Cable", price=Decimal("100000"), inventory=10),
    )

    from app.schemas.order import OrderCreate, OrderItemInput

    o1 = await order_service.place_order(
        alice,
        OrderCreate(
            items=[OrderItemInput(product_id=prod.id, quantity=1)],
            address="Tehran, St. 1",
            phone_number="+989120001111",
        ),
    )
    o2 = await order_service.place_order(
        alice,
        OrderCreate(
            items=[OrderItemInput(product_id=prod.id, quantity=2)],
            address="Tehran, St. 1",
            phone_number="+989120001111",
        ),
    )

    executor = CustomerToolExecutor(
        auth=alice,
        auth_service=auth_service,
        catalog_service=catalog_service,
        order_service=order_service,
        payment_service=payment_service,
    )

    listed = await executor.execute("list_my_orders", {"limit": 5})
    returned_ids = {o["id"] for o in listed.payload["orders"]}
    assert returned_ids == {o1.id, o2.id}
    assert len(listed.state_updates["last_order_results"]) == 2

    # Text payment proof through customer tool stays pending
    submitted = await executor.execute(
        "submit_payment_proof",
        {"order_id": o2.id, "attachment": "CARD-REF-777", "attachment_type": "text"},
    )
    assert submitted.payload["payment"]["status"] == "pending"
    assert submitted.payload["payment"]["attachments"][0]["attachment"] == "CARD-REF-777"


async def test_untagged_photo_asks_confirmation_then_submits(
    session_factory: async_sessionmaker[AsyncSession],
    bot_dispatcher,  # type: ignore[no-untyped-def]
) -> None:
    from app.bot.keyboards.payment import PaymentReceiptConfirmCallback
    from app.repositories.order_repository import OrderRepository
    from app.schemas.order import OrderCreate, OrderItemInput

    async with session_factory() as session:
        auth_s = AuthService(UserRepository(session))
        await auth_s.ensure_owner_exists(970001)
        owner = await auth_s.authenticate_telegram_user(telegram_id=970001, firstname="Owner")
        buyer = await auth_s.authenticate_telegram_user(telegram_id=970099, firstname="Buyer")
        cat_s = CatalogService(CategoryRepository(session), ProductRepository(session))
        cat = await cat_s.add_category(owner, CategoryCreate(name="Audio"))
        prod = await cat_s.create_product(
            owner,
            ProductCreate(
                category_id=cat.id,
                name="Headset",
                price=Decimal("1000000"),
                inventory=5,
            ),
        )
        order_s = OrderService(OrderRepository(session), ProductRepository(session))
        order = await order_s.place_order(
            buyer,
            OrderCreate(
                items=[OrderItemInput(product_id=prod.id, quantity=1)],
                address="Tehran, St. 2",
                phone_number="+989120009999",
            ),
        )
        await session.commit()

    sent_texts: list[str] = []
    sent_photos: list[str] = []
    callback_answers: list[str] = []

    async def _fake_bot_call(method: object, **_kwargs: object) -> bool:
        text = getattr(method, "text", None) or getattr(method, "caption", None)
        if text is not None:
            sent_texts.append(text)
        if method.__class__.__name__ == "AnswerCallbackQuery":
            callback_answers.append(getattr(method, "text", "") or "")
        return True

    async def _fake_send_photo(**kwargs: object) -> bool:
        sent_photos.append(str(kwargs.get("photo")))
        return True

    fake_bot = AsyncMock()
    fake_bot.id = 1
    fake_bot.side_effect = _fake_bot_call
    fake_bot.send_photo.side_effect = _fake_send_photo

    # Customer sends a photo with NO caption
    photo_msg = Update.model_validate(
        {
            "update_id": 1,
            "message": {
                "message_id": 50,
                "date": int(datetime.now(UTC).timestamp()),
                "chat": {"id": 970099, "type": "private"},
                "from": {"id": 970099, "is_bot": False, "first_name": "Buyer"},
                "photo": [
                    {
                        "file_id": "photo_file_123",
                        "file_unique_id": "uniq_123",
                        "width": 640,
                        "height": 480,
                    }
                ],
                "caption": "here is the receipt",
            },
        },
        context={"bot": fake_bot},
    )
    await bot_dispatcher.feed_update(fake_bot, photo_msg)
    assert f"#{order.id}" in sent_texts[-1]
    assert sent_texts[-1] == msg.RECEIPT_CONFIRM_SINGLE.format(
        order_id=order.id,
        total="1,000,000",
    )
    assert sent_photos == []  # Not forwarded to admin until customer confirms!

    # Customer taps the confirmation button
    confirm_cb = Update.model_validate(
        {
            "update_id": 2,
            "callback_query": {
                "id": "cb_confirm",
                "from": {"id": 970099, "is_bot": False, "first_name": "Buyer"},
                "chat_instance": "inst_2",
                "data": PaymentReceiptConfirmCallback(order_id=order.id).pack(),
                "message": {
                    "message_id": 51,
                    "date": int(datetime.now(UTC).timestamp()),
                    "chat": {"id": 970099, "type": "private"},
                    "text": "Should I submit this?",
                    "reply_to_message": {
                        "message_id": 50,
                        "date": int(datetime.now(UTC).timestamp()),
                        "chat": {"id": 970099, "type": "private"},
                        "photo": [
                            {
                                "file_id": "photo_file_123",
                                "file_unique_id": "uniq_123",
                                "width": 640,
                                "height": 480,
                            }
                        ],
                    },
                },
            },
        },
        context={"bot": fake_bot},
    )
    await bot_dispatcher.feed_update(fake_bot, confirm_cb)
    assert callback_answers[-1] == msg.RECEIPT_SUBMITTED_TOAST
    assert sent_photos == ["photo_file_123"]  # Forwarded to admin after confirmation!
