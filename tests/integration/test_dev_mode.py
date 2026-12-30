from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

from langgraph.checkpoint.memory import MemorySaver
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.admin.agent import AdminAgent
from app.agents.customer.agent import CustomerAgent
from app.agents.trace import TraceEvent
from app.bot import messages as msg
from app.bot.chat_mode import dev_mode_users, staff_chat_modes
from app.bot.handlers.common import chat_router_handler, cmd_dadev, cmd_dev
from app.repositories.store_repository import StoreSettingsRepository
from app.services.auth_service import AuthService
from app.services.catalog_service import CatalogService
from app.services.llm_client import LLMResponse, ToolCallRequest
from app.services.order_service import OrderService
from app.services.payment_service import PaymentService
from app.services.store_service import StoreService
from app.tools.admin.registry import AdminToolExecutor


class _ScriptedLLM:
    def __init__(self, responses: list[LLMResponse]) -> None:
        self._responses = list(responses)

    async def complete(
        self,
        *,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
    ) -> LLMResponse:
        return self._responses.pop(0)


def _fake_message(text: str = "") -> SimpleNamespace:
    return SimpleNamespace(
        text=text,
        answer=AsyncMock(),
        answer_document=AsyncMock(),
        edit_text=AsyncMock(),
        bot=AsyncMock(),
    )


async def test_dev_and_dadev_commands_owner_only(auth_service: AuthService) -> None:
    dev_mode_users.clear()
    await auth_service.ensure_owner_exists(770001)
    owner = await auth_service.authenticate_telegram_user(telegram_id=770001, firstname="Owner")
    customer = await auth_service.authenticate_telegram_user(telegram_id=770002, firstname="Ali")

    msg_denied = _fake_message("/dev")
    await cmd_dev(msg_denied, customer)  # type: ignore[arg-type]
    assert msg_denied.answer.await_args.args[0] == msg.DEV_DENIED
    assert 770002 not in dev_mode_users

    msg_on = _fake_message("/dev")
    await cmd_dev(msg_on, owner)  # type: ignore[arg-type]
    assert msg_on.answer.await_args.args[0] == msg.DEV_ENABLED
    assert 770001 in dev_mode_users

    msg_off_denied = _fake_message("/dadev")
    await cmd_dadev(msg_off_denied, customer)  # type: ignore[arg-type]
    assert msg_off_denied.answer.await_args.args[0] == msg.DEV_DENIED

    msg_off = _fake_message("/dadev")
    await cmd_dadev(msg_off, owner)  # type: ignore[arg-type]
    assert msg_off.answer.await_args.args[0] == msg.DEV_DISABLED
    assert 770001 not in dev_mode_users


async def test_admin_agent_emits_live_trace_per_node_and_survives_callback_error(
    auth_service: AuthService,
    catalog_service: CatalogService,
    order_service: OrderService,
    payment_service: PaymentService,
) -> None:
    await auth_service.ensure_owner_exists(770010)
    owner = await auth_service.authenticate_telegram_user(telegram_id=770010, firstname="Owner")

    llm = _ScriptedLLM(
        [
            LLMResponse(
                content=None,
                tool_calls=[
                    ToolCallRequest(
                        id="t1",
                        name="add_category",
                        arguments={"category_name": "DevModeCat"},
                    )
                ],
            ),
            LLMResponse(content="Done creating DevModeCat."),
        ]
    )
    agent = AdminAgent(llm_client=llm, checkpointer=MemorySaver())
    executor = AdminToolExecutor(
        auth=owner,
        auth_service=auth_service,
        catalog_service=catalog_service,
        order_service=order_service,
        payment_service=payment_service,
    )

    events: list[TraceEvent] = []

    async def _on_trace(event: TraceEvent) -> None:
        events.append(event)

    reply = await agent.handle_message(
        auth=owner,
        user_text="Create category DevModeCat",
        tool_executor=executor,
        on_trace=_on_trace,
    )
    assert "DevModeCat" in reply.text
    assert [e.node for e in events] == ["agent", "tools", "agent"]
    assert events[0].decision == "call_tool → add_category"
    assert events[1].tool_results[0]["status"] == "ok"
    assert events[2].decision == "final_reply → END"

    # Failing trace callback must never break the turn.
    llm2 = _ScriptedLLM([LLMResponse(content="Still works.")])
    agent2 = AdminAgent(llm_client=llm2, checkpointer=MemorySaver())

    async def _broken_trace(_event: TraceEvent) -> None:
        raise RuntimeError("telegram timeout")

    reply2 = await agent2.handle_message(
        auth=owner,
        user_text="Hello",
        tool_executor=executor,
        on_trace=_broken_trace,
    )
    assert reply2.text == "Still works."


async def test_chat_router_sends_separate_live_trace_messages_without_editing(
    db_session: AsyncSession,
    auth_service: AuthService,
    catalog_service: CatalogService,
    order_service: OrderService,
    payment_service: PaymentService,
) -> None:
    store_service = StoreService(StoreSettingsRepository(db_session))
    dev_mode_users.clear()
    staff_chat_modes.clear()
    try:
        await auth_service.ensure_owner_exists(770020)
        owner = await auth_service.authenticate_telegram_user(telegram_id=770020, firstname="Owner")

        llm = _ScriptedLLM(
            [
                LLMResponse(
                    content=None,
                    tool_calls=[
                        ToolCallRequest(
                            id="c1",
                            name="get_categories",
                            arguments={},
                        )
                    ],
                ),
                LLMResponse(content="Here are the categories."),
            ]
        )
        admin_agent = AdminAgent(llm_client=llm, checkpointer=MemorySaver())
        customer_agent = CustomerAgent(llm_client=_ScriptedLLM([]), checkpointer=MemorySaver())

        # Enable dev mode and send one admin chat message.
        await cmd_dev(_fake_message("/dev"), owner)  # type: ignore[arg-type]
        msg = _fake_message("list categories")
        await chat_router_handler(
            msg,  # type: ignore[arg-type]
            auth=owner,
            auth_service=auth_service,
            catalog_service=catalog_service,
            order_service=order_service,
            payment_service=payment_service,
            store_service=store_service,
            customer_agent=customer_agent,
            admin_agent=admin_agent,
        )

        # 3 separate trace messages (agent → tools → agent) + 1 final reply = 4 calls, 0 edits.
        assert msg.answer.await_count == 4
        assert msg.edit_text.await_count == 0
        sent = [call.args[0] for call in msg.answer.await_args_list]
        assert "▶ <b>Node:</b> <code>agent</code>" in sent[0]
        assert "call_tool → get_categories" in sent[0]
        assert "▶ <b>Node:</b> <code>tools</code>" in sent[1]
        assert "▶ <b>Node:</b> <code>agent</code>" in sent[2]
        assert "final_reply → END" in sent[2]
        assert "Here are the categories." in sent[3]

        # Customer agent also emits live traces when owner switches to customer mode.
        staff_chat_modes[770020] = "customer"
        cust_llm = _ScriptedLLM([LLMResponse(content="Hi shopper!")])
        customer_agent2 = CustomerAgent(llm_client=cust_llm, checkpointer=MemorySaver())
        msg2 = _fake_message("hello")
        await chat_router_handler(
            msg2,  # type: ignore[arg-type]
            auth=owner,
            auth_service=auth_service,
            catalog_service=catalog_service,
            order_service=order_service,
            payment_service=payment_service,
            store_service=store_service,
            customer_agent=customer_agent2,
            admin_agent=admin_agent,
        )
        assert msg2.answer.await_count == 2
        assert "Dev Trace</b> · customer" in msg2.answer.await_args_list[0].args[0]
        assert msg2.edit_text.await_count == 0
        assert "Hi shopper!" in msg2.answer.await_args_list[1].args[0]

        # Verify /dadev silences traces.
        await cmd_dadev(_fake_message("/dadev"), owner)  # type: ignore[arg-type]
        cust_llm2 = _ScriptedLLM([LLMResponse(content="No trace now.")])
        customer_agent3 = CustomerAgent(llm_client=cust_llm2, checkpointer=MemorySaver())
        msg3 = _fake_message("hello again")
        await chat_router_handler(
            msg3,  # type: ignore[arg-type]
            auth=owner,
            auth_service=auth_service,
            catalog_service=catalog_service,
            order_service=order_service,
            payment_service=payment_service,
            store_service=store_service,
            customer_agent=customer_agent3,
            admin_agent=admin_agent,
        )
        assert msg3.answer.await_count == 1
        assert "No trace now." in msg3.answer.await_args_list[0].args[0]
    finally:
        dev_mode_users.clear()
        staff_chat_modes.clear()
