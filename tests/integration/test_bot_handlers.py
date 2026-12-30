from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

from aiogram.filters import CommandObject
from aiogram.types import Update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bot import messages as msg
from app.bot.handlers.admin import cmd_addadmin, cmd_admins, cmd_removeadmin
from app.bot.handlers.common import cmd_myrole, cmd_reset
from app.models.enums import UserRole
from app.repositories.user_repository import UserRepository
from app.services.auth_service import AuthService


def _fake_message() -> SimpleNamespace:
    return SimpleNamespace(answer=AsyncMock())


async def test_myrole_displays_authenticated_context(auth_service: AuthService) -> None:
    auth = await auth_service.authenticate_telegram_user(telegram_id=910001, firstname="Nima")
    message = _fake_message()

    await cmd_myrole(message, auth)  # type: ignore[arg-type]

    sent_text = message.answer.await_args.args[0]
    assert "910001" in sent_text
    assert "customer" in sent_text


async def test_owner_admin_commands_end_to_end(auth_service: AuthService) -> None:
    await auth_service.ensure_owner_exists(920001)
    owner = await auth_service.authenticate_telegram_user(telegram_id=920001, firstname="Owner")

    msg_add = _fake_message()
    await cmd_addadmin(
        msg_add,  # type: ignore[arg-type]
        CommandObject(prefix="/", command="addadmin", args="920002 support"),
        owner,
        auth_service,
    )
    assert "920002" in msg_add.answer.await_args.args[0]
    assert UserRole.SUPPORT.value in msg_add.answer.await_args.args[0]

    msg_list = _fake_message()
    await cmd_admins(msg_list, owner, auth_service)  # type: ignore[arg-type]
    listed = msg_list.answer.await_args.args[0]
    assert "920001" in listed
    assert "920002" in listed

    msg_remove = _fake_message()
    await cmd_removeadmin(
        msg_remove,  # type: ignore[arg-type]
        CommandObject(prefix="/", command="removeadmin", args="920002"),
        owner,
        auth_service,
    )
    assert "customer" in msg_remove.answer.await_args.args[0]


async def test_dispatcher_runs_auth_middleware_before_permission_filter(
    session_factory: async_sessionmaker[AsyncSession],
    bot_dispatcher,  # type: ignore[no-untyped-def]
) -> None:
    async with session_factory() as session:
        service = AuthService(UserRepository(session))
        await service.ensure_owner_exists(930001)
        await session.commit()

    dispatcher = bot_dispatcher
    sent_texts: list[str] = []

    async def _fake_bot_call(method: object, **_kwargs: object) -> bool:
        text = getattr(method, "text", None)
        if text is not None:
            sent_texts.append(text)
        return True

    fake_bot = AsyncMock()
    fake_bot.id = 1
    fake_bot.side_effect = _fake_bot_call

    def _command_update(update_id: int, user_id: int, text: str) -> Update:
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

    await dispatcher.feed_update(fake_bot, _command_update(1, 930001, "/admins"))
    assert msg.ADMINS_TITLE in sent_texts[-1]
    assert "930001" in sent_texts[-1]

    await dispatcher.feed_update(fake_bot, _command_update(2, 930099, "/admins"))
    assert sent_texts[-1] == msg.PERMISSION_DENIED


async def test_reset_command_clears_active_agent_thread_only(
    auth_service: AuthService,
) -> None:
    from langgraph.checkpoint.memory import MemorySaver

    from app.agents.admin.agent import AdminAgent
    from app.agents.customer.agent import CustomerAgent
    from app.bot.chat_mode import staff_chat_modes

    checkpointer = MemorySaver()
    customer_agent = CustomerAgent(llm_client=None, checkpointer=checkpointer)  # type: ignore[arg-type]
    admin_agent = AdminAgent(llm_client=None, checkpointer=checkpointer)  # type: ignore[arg-type]

    await auth_service.ensure_owner_exists(940001)
    owner = await auth_service.authenticate_telegram_user(telegram_id=940001, firstname="Owner")

    await customer_agent.update_state_values(
        940001,
        {"messages": [{"role": "user", "content": "hi"}], "search_criteria": {"keyword": "mac"}},
    )
    await admin_agent.update_state_values(
        940001,
        {"messages": [{"role": "user", "content": "report"}], "product_filters": {"limit": 5}},
    )

    staff_chat_modes.pop(940001, None)
    try:
        # Owner defaults to admin mode -> resets ONLY admin thread
        msg_admin = _fake_message()
        await cmd_reset(
            msg_admin,  # type: ignore[arg-type]
            owner,
            customer_agent=customer_agent,
            admin_agent=admin_agent,
        )
        assert msg_admin.answer.await_args.args[0] == msg.RESET_SUCCESS.format(mode="admin")
        assert await admin_agent.get_state_values(940001) == {}
        assert (await customer_agent.get_state_values(940001))["search_criteria"] == {
            "keyword": "mac"
        }

        # Switch owner to customer mode -> resets ONLY customer thread
        staff_chat_modes[940001] = "customer"
        msg_cust = _fake_message()
        await cmd_reset(
            msg_cust,  # type: ignore[arg-type]
            owner,
            customer_agent=customer_agent,
            admin_agent=admin_agent,
        )
        assert msg_cust.answer.await_args.args[0] == msg.RESET_SUCCESS.format(mode="customer")
        assert await customer_agent.get_state_values(940001) == {}
    finally:
        staff_chat_modes.pop(940001, None)
