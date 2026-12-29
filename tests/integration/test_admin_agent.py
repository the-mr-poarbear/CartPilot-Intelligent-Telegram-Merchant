from typing import Any

from langgraph.checkpoint.memory import MemorySaver

from app.agents.admin.agent import AdminAgent
from app.bot.handlers.common import _staff_chat_mode, get_effective_chat_mode
from app.services.auth_service import AuthService
from app.services.catalog_service import CatalogService
from app.services.llm_client import LLMResponse, ToolCallRequest
from app.services.order_service import OrderService
from app.services.payment_service import PaymentService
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


async def test_admin_agent_creates_category_via_natural_language(
    auth_service: AuthService,
    catalog_service: CatalogService,
    order_service: OrderService,
    payment_service: PaymentService,
) -> None:
    await auth_service.ensure_owner_exists(530001)
    owner = await auth_service.authenticate_telegram_user(telegram_id=530001, firstname="Owner")

    llm = _ScriptedLLM(
        [
            LLMResponse(
                content=None,
                tool_calls=[
                    ToolCallRequest(
                        id="a1",
                        name="add_category",
                        arguments={"category_name": "Gaming Accessories"},
                    )
                ],
            ),
            LLMResponse(content="Created category Gaming Accessories."),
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

    reply = await agent.handle_message(
        auth=owner,
        user_text="Create a category called Gaming Accessories.",
        tool_executor=executor,
    )
    assert "Gaming Accessories" in reply.text
    cats = await catalog_service.get_categories()
    assert any(c.name == "Gaming Accessories" for c in cats)


async def test_routing_never_lets_customer_enter_admin_mode(
    auth_service: AuthService,
) -> None:
    await auth_service.ensure_owner_exists(530010)
    owner = await auth_service.authenticate_telegram_user(telegram_id=530010, firstname="Owner")
    customer = await auth_service.authenticate_telegram_user(telegram_id=530011, firstname="Cust")

    # Even if someone somehow mutated _staff_chat_mode for a customer ID, DB role wins.
    _staff_chat_mode[customer.telegram_id] = "admin"
    try:
        assert get_effective_chat_mode(customer) == "customer"
        assert get_effective_chat_mode(owner) == "admin"

        _staff_chat_mode[owner.telegram_id] = "customer"
        assert get_effective_chat_mode(owner) == "customer"
    finally:
        _staff_chat_mode.pop(customer.telegram_id, None)
        _staff_chat_mode.pop(owner.telegram_id, None)
