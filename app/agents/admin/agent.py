import json
import logging
import time
from dataclasses import dataclass
from typing import Any

from app.agents.prompts.admin import build_admin_system_prompt
from app.agents.state.admin_state import AdminAgentState
from app.agents.state.customer_state import trim_messages
from app.agents.trace import (
    TraceCallback,
    TraceEvent,
    is_tool_error_payload,
    safe_emit_trace,
)
from app.schemas.user import AuthContext
from app.services.llm_client import ChatLLMClient, LLMProviderError
from app.tools.admin.registry import AdminToolExecutor, build_admin_tool_specs

logger = logging.getLogger(__name__)

MAX_ADMIN_STEPS = 6


@dataclass(frozen=True)
class AgentReply:
    """Agent text reply plus optional pagination metadata or interactive UI view."""

    text: str
    pagination: dict[str, Any] | None = None
    ui_view: dict[str, Any] | None = None


class AdminAgent:
    """LangGraph-orchestrated staff/admin assistant with role-filtered tool specs."""

    def __init__(
        self,
        *,
        llm_client: ChatLLMClient,
        checkpointer: Any,
        max_steps: int = MAX_ADMIN_STEPS,
    ) -> None:
        self._llm = llm_client
        self._checkpointer = checkpointer
        self._max_steps = max_steps

    def _build_graph(
        self,
        auth: AuthContext,
        tool_executor: AdminToolExecutor,
        *,
        on_trace: TraceCallback | None = None,
    ) -> Any:
        from langgraph.graph import END, START, StateGraph

        role_tool_specs = build_admin_tool_specs(auth)

        async def agent_node(state: AdminAgentState) -> dict[str, Any]:
            started_at = time.perf_counter()
            system_prompt = build_admin_system_prompt(
                auth=auth,
                product_filters=state.get("product_filters"),
                order_filters=state.get("order_filters"),
                last_product_results=state.get("last_product_results"),
                last_order_results=state.get("last_order_results"),
            )
            history = trim_messages(state.get("messages") or [])
            llm_messages = [{"role": "system", "content": system_prompt}, *history]

            response = await self._llm.complete(messages=llm_messages, tools=role_tool_specs)
            duration_ms = int((time.perf_counter() - started_at) * 1000)
            step_count = state.get("step_count", 0) + 1

            if response.tool_calls:
                tool_names = ", ".join(call.name for call in response.tool_calls)
                decision = (
                    f"max_steps_reached → END (wanted: {tool_names})"
                    if step_count >= self._max_steps
                    else f"call_tool → {tool_names}"
                )
                await safe_emit_trace(
                    on_trace,
                    TraceEvent(
                        agent_name="admin",
                        node="agent",
                        step=step_count,
                        max_steps=self._max_steps,
                        duration_ms=duration_ms,
                        decision=decision,
                        tool_calls=[
                            {"name": call.name, "args": call.arguments}
                            for call in response.tool_calls
                        ],
                    ),
                )
                assistant_msg: dict[str, Any] = {
                    "role": "assistant",
                    "content": response.content or "",
                    "tool_calls": [
                        {
                            "id": call.id,
                            "type": "function",
                            "function": {
                                "name": call.name,
                                "arguments": json.dumps(call.arguments, ensure_ascii=False),
                            },
                        }
                        for call in response.tool_calls
                    ],
                }
                if response.reasoning_details is not None:
                    assistant_msg["reasoning_details"] = response.reasoning_details
                return {
                    "messages": [*history, assistant_msg],
                    "step_count": step_count,
                    "final_reply": None,
                }

            await safe_emit_trace(
                on_trace,
                TraceEvent(
                    agent_name="admin",
                    node="agent",
                    step=step_count,
                    max_steps=self._max_steps,
                    duration_ms=duration_ms,
                    decision="final_reply → END",
                ),
            )
            reply_text = (response.content or "").strip() or (
                "I couldn't generate a response for that. Could you rephrase your request?"
            )
            return {
                "messages": trim_messages([*history, {"role": "assistant", "content": reply_text}]),
                "step_count": step_count,
                "final_reply": reply_text,
            }

        async def tool_node(state: AdminAgentState) -> dict[str, Any]:
            started_at = time.perf_counter()
            messages = list(state.get("messages") or [])
            last_msg = messages[-1] if messages else {}
            tool_calls = last_msg.get("tool_calls") or []

            updates: dict[str, Any] = {}
            new_tool_messages: list[dict[str, Any]] = []
            trace_results: list[dict[str, Any]] = []
            for call in tool_calls:
                call_id = call["id"]
                fn = call["function"]
                fn_name = fn["name"]
                try:
                    fn_args = json.loads(fn.get("arguments") or "{}")
                except json.JSONDecodeError:
                    fn_args = {}

                result = await tool_executor.execute(fn_name, fn_args)
                updates.update(result.state_updates)
                trace_results.append(
                    {
                        "name": fn_name,
                        "status": "error" if is_tool_error_payload(result.payload) else "ok",
                        "result": result.payload,
                    }
                )
                new_tool_messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call_id,
                        "name": fn_name,
                        "content": json.dumps(result.payload, ensure_ascii=False, default=str),
                    }
                )

            duration_ms = int((time.perf_counter() - started_at) * 1000)
            state_delta = sorted(key for key in updates if key != "messages")
            await safe_emit_trace(
                on_trace,
                TraceEvent(
                    agent_name="admin",
                    node="tools",
                    step=state.get("step_count", 0),
                    max_steps=self._max_steps,
                    duration_ms=duration_ms,
                    tool_results=trace_results,
                    state_delta=state_delta,
                ),
            )
            updates["messages"] = [*messages, *new_tool_messages]
            return updates

        def route_after_agent(state: AdminAgentState) -> str:
            if state.get("final_reply") is not None:
                return END
            if state.get("step_count", 0) >= self._max_steps:
                return END
            messages = state.get("messages") or []
            if messages and messages[-1].get("tool_calls"):
                return "tools"
            return END

        graph = StateGraph(AdminAgentState)
        graph.add_node("agent", agent_node)
        graph.add_node("tools", tool_node)
        graph.add_edge(START, "agent")
        graph.add_conditional_edges("agent", route_after_agent, {"tools": "tools", END: END})
        graph.add_edge("tools", "agent")
        return graph.compile(checkpointer=self._checkpointer)

    async def get_state_values(self, telegram_id: int) -> dict[str, Any]:
        """Read saved conversation state for manual pagination callbacks."""
        config = {"configurable": {"thread_id": f"admin:{telegram_id}"}}
        snapshot = await self._checkpointer.aget_tuple(config)
        if snapshot is None:
            return {}
        return dict(snapshot.checkpoint.get("channel_values") or {})

    async def update_state_values(self, telegram_id: int, updates: dict[str, Any]) -> None:
        """Persist pagination updates into the admin thread checkpoint."""
        from langgraph.graph import START, StateGraph

        async def _noop(state: AdminAgentState) -> dict[str, Any]:
            return {}

        config = {"configurable": {"thread_id": f"admin:{telegram_id}"}}
        builder = StateGraph(AdminAgentState)
        builder.add_node("noop", _noop)
        builder.add_edge(START, "noop")
        graph = builder.compile(checkpointer=self._checkpointer)
        await graph.aupdate_state(config, updates, as_node="noop")

    async def reset_state(self, telegram_id: int) -> None:
        """Delete this staff member's saved LangGraph admin conversation thread only."""
        thread_id = f"admin:{telegram_id}"
        delete_fn = getattr(self._checkpointer, "adelete_thread", None)
        if delete_fn is not None:
            await delete_fn(thread_id)
            return
        await self.update_state_values(
            telegram_id,
            {
                "messages": [],
                "product_filters": None,
                "order_filters": None,
                "last_product_results": None,
                "last_order_results": None,
                "last_pagination": None,
                "ui_view": None,
            },
        )

    async def handle_message(
        self,
        *,
        auth: AuthContext,
        user_text: str,
        tool_executor: AdminToolExecutor,
        thread_id: str | None = None,
        on_trace: TraceCallback | None = None,
    ) -> AgentReply:
        """Run one staff/admin conversation turn with role-filtered tools."""
        resolved_thread = thread_id or f"admin:{auth.telegram_id}"
        config = {"configurable": {"thread_id": resolved_thread}}
        graph = self._build_graph(auth, tool_executor, on_trace=on_trace)

        snapshot = await graph.aget_state(config)
        existing_values: dict[str, Any] = getattr(snapshot, "values", None) or {}
        existing_messages = trim_messages(existing_values.get("messages") or [])

        turn_input: AdminAgentState = {
            "telegram_id": auth.telegram_id,
            "thread_id": resolved_thread,
            "current_agent": "admin",
            "step_count": 0,
            "final_reply": None,
            "last_pagination": None,
            "ui_view": None,
            "messages": [*existing_messages, {"role": "user", "content": user_text}],
        }

        try:
            final_state = await graph.ainvoke(turn_input, config=config)
        except LLMProviderError:
            raise
        except Exception:
            logger.exception("AdminAgent execution failed", extra={"telegram_id": auth.telegram_id})
            raise

        reply = final_state.get("final_reply") or (
            "I reached the limit for steps on that request. "
            "Could you break it into a smaller action?"
        )
        return AgentReply(
            text=str(reply),
            pagination=final_state.get("last_pagination"),
            ui_view=final_state.get("ui_view"),
        )
