from decimal import Decimal
from typing import Any

import pytest
from langgraph.checkpoint.memory import MemorySaver

from app.agents.customer.agent import CustomerAgent
from app.models.enums import CategoryArgDataType
from app.schemas.catalog import CategoryArgCreate, CategoryCreate, ProductCreate
from app.services.auth_service import AuthService
from app.services.catalog_service import CatalogService
from app.services.llm_client import LLMProviderError, LLMResponse, ToolCallRequest
from app.services.order_service import OrderService
from app.tools.customer.registry import CustomerToolExecutor


class _ScriptedLLM:
    """Deterministic fake LLM returning queued responses while capturing prompts."""

    def __init__(self, responses: list[LLMResponse]) -> None:
        self._responses = list(responses)
        self.captured_messages: list[list[dict[str, Any]]] = []

    async def complete(
        self,
        *,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
    ) -> LLMResponse:
        self.captured_messages.append(messages)
        if not self._responses:
            raise AssertionError("No more scripted LLM responses configured.")
        return self._responses.pop(0)


async def test_customer_agent_preserves_multi_turn_search_context(
    auth_service: AuthService,
    catalog_service: CatalogService,
    order_service: OrderService,
) -> None:
    await auth_service.ensure_owner_exists(400001)
    owner = await auth_service.authenticate_telegram_user(telegram_id=400001, firstname="Owner")
    customer = await auth_service.authenticate_telegram_user(telegram_id=400002, firstname="Mina")

    cat = await catalog_service.add_category(owner, CategoryCreate(name="Headphones"))
    await catalog_service.add_category_attribute(
        owner,
        CategoryArgCreate(
            category_id=cat.id,
            arg_name="noise_cancellation",
            data_type=CategoryArgDataType.BOOLEAN,
            is_filterable=True,
        ),
    )
    p1 = await catalog_service.create_product(
        owner,
        ProductCreate(
            category_id=cat.id,
            name="Budget Wireless",
            price=Decimal("1900000"),
            inventory=8,
            attributes={"noise_cancellation": False},
        ),
    )
    p2 = await catalog_service.create_product(
        owner,
        ProductCreate(
            category_id=cat.id,
            name="QuietPro Wireless",
            price=Decimal("2800000"),
            inventory=4,
            attributes={"noise_cancellation": True},
        ),
    )

    llm = _ScriptedLLM(
        [
            # Turn 1: agent searches wireless products
            LLMResponse(
                content=None,
                tool_calls=[
                    ToolCallRequest(
                        id="c1",
                        name="find_products",
                        arguments={"keyword": "wireless"},
                    )
                ],
            ),
            LLMResponse(content="I found 2 wireless headphones: Budget Wireless and QuietPro."),
            # Turn 2: agent uses saved ranked results to inspect product 2 ("the second one")
            LLMResponse(
                content=None,
                tool_calls=[
                    ToolCallRequest(id="c2", name="get_product", arguments={"product_id": p2.id})
                ],
            ),
            LLMResponse(content="Yes, QuietPro Wireless has noise cancellation."),
        ]
    )
    agent = CustomerAgent(llm_client=llm, checkpointer=MemorySaver())
    executor = CustomerToolExecutor(
        auth=customer,
        auth_service=auth_service,
        catalog_service=catalog_service,
        order_service=order_service,
    )

    reply1 = await agent.handle_message(
        telegram_id=customer.telegram_id,
        user_text="Show me wireless headphones",
        tool_executor=executor,
    )
    assert "QuietPro" in reply1

    reply2 = await agent.handle_message(
        telegram_id=customer.telegram_id,
        user_text="Does the second one have noise cancellation?",
        tool_executor=executor,
    )
    assert "noise cancellation" in reply2

    # Turn 2's system prompt must include persisted search context from Turn 1
    turn2_system_prompt = llm.captured_messages[2][0]["content"]
    assert "QuietPro Wireless" in turn2_system_prompt
    assert str(p1.id) in turn2_system_prompt
    assert str(p2.id) in turn2_system_prompt


async def test_customer_agent_propagates_llm_outage_cleanly(
    auth_service: AuthService,
    catalog_service: CatalogService,
    order_service: OrderService,
) -> None:
    customer = await auth_service.authenticate_telegram_user(telegram_id=400099, firstname="Ali")

    class _DownLLM:
        async def complete(
            self,
            *,
            messages: list[dict[str, Any]],
            tools: list[dict[str, Any]] | None = None,
        ) -> LLMResponse:
            raise LLMProviderError("The AI assistant is temporarily unavailable.")

    agent = CustomerAgent(llm_client=_DownLLM(), checkpointer=MemorySaver())
    executor = CustomerToolExecutor(
        auth=customer,
        auth_service=auth_service,
        catalog_service=catalog_service,
        order_service=order_service,
    )

    with pytest.raises(LLMProviderError):
        await agent.handle_message(
            telegram_id=customer.telegram_id,
            user_text="hi",
            tool_executor=executor,
        )
