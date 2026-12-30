from typing import Any, TypedDict

MAX_HISTORY_MESSAGES = 12


class CustomerAgentState(TypedDict, total=False):
    """Persistent multi-turn state for the CartPilot Customer Agent."""

    telegram_id: int
    thread_id: str
    current_agent: str
    intent: str | None
    search_criteria: dict[str, Any]
    last_search_results: list[dict[str, Any]]
    last_order_results: list[dict[str, Any]]
    last_pagination: dict[str, Any] | None
    current_view: dict[str, Any] | None
    ui_view: dict[str, Any] | None
    pending_question: str | None
    active_order_id: int | None
    messages: list[dict[str, Any]]
    final_reply: str | None
    step_count: int


def trim_messages(
    messages: list[dict[str, Any]],
    *,
    max_messages: int = MAX_HISTORY_MESSAGES,
) -> list[dict[str, Any]]:
    """Trim conversation messages without orphaning leading ``tool`` messages."""
    if len(messages) <= max_messages:
        return list(messages)

    trimmed = list(messages[-max_messages:])
    while trimmed and trimmed[0].get("role") == "tool":
        trimmed.pop(0)
    return trimmed
