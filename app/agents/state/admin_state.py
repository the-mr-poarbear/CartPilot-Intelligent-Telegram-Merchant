from typing import Any, TypedDict

MAX_HISTORY_MESSAGES = 12


class AdminAgentState(TypedDict, total=False):
    """Persistent multi-turn state for staff/admin conversations."""

    telegram_id: int
    thread_id: str
    current_agent: str
    intent: str | None
    product_filters: dict[str, Any]
    order_filters: dict[str, Any]
    last_product_results: list[dict[str, Any]]
    last_order_results: list[dict[str, Any]]
    last_pagination: dict[str, Any] | None
    ui_view: dict[str, Any] | None
    messages: list[dict[str, Any]]
    final_reply: str | None
    step_count: int
