from datetime import UTC, datetime
from unittest.mock import AsyncMock

from aiogram.types import Update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bot import messages as msg
from app.bot.keyboards.ticket import TicketActionCallback
from app.models.enums import UserRole
from app.repositories.category_repository import CategoryRepository
from app.repositories.order_repository import OrderRepository
from app.repositories.product_repository import ProductRepository
from app.repositories.ticket_repository import TicketRepository
from app.repositories.user_repository import UserRepository
from app.services.auth_service import AuthService
from app.services.catalog_service import CatalogService
from app.services.order_service import OrderService
from app.services.ticket_service import TicketService
from app.tools.customer.registry import CustomerToolExecutor


async def test_ask_human_tool_notifies_staff_and_inline_callbacks_work(
    session_factory: async_sessionmaker[AsyncSession],
    bot_dispatcher,  # type: ignore[no-untyped-def]
) -> None:
    created_notifications = []

    async with session_factory() as session:
        auth_s = AuthService(UserRepository(session))
        await auth_s.ensure_owner_exists(620001)
        owner = await auth_s.authenticate_telegram_user(telegram_id=620001, firstname="Owner")
        await auth_s.add_admin(owner, target_telegram_id=620002, role=UserRole.SUPPORT)
        customer = await auth_s.authenticate_telegram_user(
            telegram_id=620099,
            username="buyer_user",
            firstname="Sara",
        )
        order_repo = OrderRepository(session)
        prod_repo = ProductRepository(session)
        ticket_s = TicketService(TicketRepository(session), order_repo)

        async def _on_created(ticket) -> None:  # type: ignore[no-untyped-def]
            created_notifications.append(ticket)

        executor = CustomerToolExecutor(
            auth=customer,
            auth_service=auth_s,
            catalog_service=CatalogService(CategoryRepository(session), prod_repo),
            order_service=OrderService(order_repo, prod_repo),
            ticket_service=ticket_s,
            on_ticket_created=_on_created,
        )
        res = await executor.execute("ask_human", {"reason": "Want to request a refund"})
        ticket_id = res.payload["ticket"]["id"]
        await session.commit()

    assert len(created_notifications) == 1
    assert created_notifications[0].customer_username == "buyer_user"

    callback_answers: list[str] = []
    sent_messages: list[str] = []

    async def _fake_bot_call(method: object, **_kwargs: object) -> bool:
        if method.__class__.__name__ == "AnswerCallbackQuery":
            callback_answers.append(getattr(method, "text", "") or "")
        return True

    async def _fake_send_message(**kwargs: object) -> bool:
        text = kwargs.get("text")
        if isinstance(text, str):
            sent_messages.append(text)
        return True

    fake_bot = AsyncMock()
    fake_bot.id = 1
    fake_bot.side_effect = _fake_bot_call
    fake_bot.send_message.side_effect = _fake_send_message

    def _cb(update_id: int, user_id: int, action: str) -> Update:
        return Update.model_validate(
            {
                "update_id": update_id,
                "callback_query": {
                    "id": f"cb_tkt_{update_id}",
                    "from": {"id": user_id, "is_bot": False, "first_name": "User"},
                    "chat_instance": "inst_tkt",
                    "data": TicketActionCallback(ticket_id=ticket_id, action=action).pack(),
                    "message": {
                        "message_id": 200,
                        "date": int(datetime.now(UTC).timestamp()),
                        "chat": {"id": user_id, "type": "private"},
                        "text": "Ticket",
                    },
                },
            },
            context={"bot": fake_bot},
        )

    # Customer denied on ticket callback
    await bot_dispatcher.feed_update(fake_bot, _cb(1, 620099, "assign"))
    assert callback_answers[-1] == msg.PERMISSION_DENIED

    # Support assigns then resolves ticket
    await bot_dispatcher.feed_update(fake_bot, _cb(2, 620002, "assign"))
    assert callback_answers[-1] == msg.TICKET_ASSIGNED_TOAST.format(ticket_id=ticket_id)

    await bot_dispatcher.feed_update(fake_bot, _cb(3, 620002, "resolve"))
    assert callback_answers[-1] == msg.TICKET_RESOLVED_TOAST.format(ticket_id=ticket_id)
    assert any(
        msg.TICKET_RESOLVED_CUSTOMER.format(ticket_id=ticket_id) == m for m in sent_messages
    )
