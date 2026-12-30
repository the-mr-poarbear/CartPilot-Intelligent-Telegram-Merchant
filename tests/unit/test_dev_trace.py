from app.agents.trace import (
    MAX_TRACE_MESSAGE_CHARS,
    TraceEvent,
    format_trace_event_html,
    is_tool_error_payload,
)
from app.bot.chat_mode import dev_mode_users, is_dev_mode_enabled, set_dev_mode
from app.core.permissions import get_role_permissions
from app.models.enums import UserRole
from app.schemas.user import AuthContext


def _auth(telegram_id: int, role: UserRole, *, is_active: bool = True) -> AuthContext:
    return AuthContext(
        user_id=telegram_id,
        telegram_id=telegram_id,
        role=role,
        is_active=is_active,
        firstname="Tester",
        permissions=get_role_permissions(role),
    )


def test_format_agent_final_reply_matches_expected_layout() -> None:
    rendered = format_trace_event_html(
        TraceEvent(
            agent_name="admin",
            node="agent",
            step=2,
            max_steps=6,
            duration_ms=610,
            decision="final_reply → END",
        )
    )
    assert rendered == (
        "🛠 <b>Dev Trace</b> · admin (step 2/6)\n"
        "▶ <b>Node:</b> <code>agent</code> (610 ms)\n"
        "<b>Decision:</b> <code>final_reply → END</code>"
    )


def test_format_agent_tool_call_and_tool_result_expandable_and_escaped() -> None:
    call_html = format_trace_event_html(
        TraceEvent(
            agent_name="customer",
            node="agent",
            step=1,
            max_steps=6,
            duration_ms=842,
            decision="call_tool → find_products",
            tool_calls=[{"name": "find_products", "args": {"keyword": "<iPhone> اپل"}}],
        )
    )
    assert "<blockquote expandable>" in call_html
    assert "&lt;iPhone&gt; اپل" in call_html

    tool_html = format_trace_event_html(
        TraceEvent(
            agent_name="customer",
            node="tools",
            step=1,
            max_steps=6,
            duration_ms=48,
            tool_results=[
                {"name": "find_products", "status": "ok", "result": {"count": 2}}
            ],
            state_delta=["last_search_results", "ui_view"],
        )
    )
    assert "<b>Tool:</b> <code>find_products</code> → <code>ok</code>" in tool_html
    assert "<b>State Δ:</b> <code>last_search_results, ui_view</code>" in tool_html
    assert "<blockquote expandable><b>Result:</b>" in tool_html


def test_format_trace_handles_huge_payload_without_breaking_tags() -> None:
    huge = "x" * 10_000
    rendered = format_trace_event_html(
        TraceEvent(
            agent_name="admin",
            node="tools",
            step=1,
            max_steps=6,
            duration_ms=10,
            tool_results=[
                {"name": f"t_{i}", "status": "ok", "result": {"blob": huge}} for i in range(12)
            ],
            state_delta=["a", "b"],
        )
    )
    assert len(rendered) <= MAX_TRACE_MESSAGE_CHARS
    assert rendered.count("<code>") == rendered.count("</code>")
    assert rendered.count("<blockquote expandable>") == rendered.count("</blockquote>")


def test_is_tool_error_payload() -> None:
    assert is_tool_error_payload({"error": "boom"}) is True
    assert is_tool_error_payload({"ok": False}) is True
    assert is_tool_error_payload({"ok": True, "items": []}) is False
    assert is_tool_error_payload(["list"]) is False


def test_dev_mode_restricted_to_active_owner() -> None:
    dev_mode_users.clear()
    owner = _auth(1001, UserRole.OWNER)
    inactive_owner = _auth(1002, UserRole.OWNER, is_active=False)
    admin = _auth(1003, UserRole.ADMIN)
    support = _auth(1004, UserRole.SUPPORT)
    customer = _auth(1005, UserRole.CUSTOMER)

    assert set_dev_mode(admin, True) is False
    assert set_dev_mode(support, True) is False
    assert set_dev_mode(customer, True) is False
    assert set_dev_mode(inactive_owner, True) is False

    # Even if a non-owner ID somehow appears in the set, guard still returns False.
    dev_mode_users.update({admin.telegram_id, customer.telegram_id, inactive_owner.telegram_id})
    assert is_dev_mode_enabled(admin) is False
    assert is_dev_mode_enabled(customer) is False
    assert is_dev_mode_enabled(inactive_owner) is False

    assert set_dev_mode(owner, True) is True
    assert is_dev_mode_enabled(owner) is True
    assert set_dev_mode(owner, False) is True
    assert is_dev_mode_enabled(owner) is False
    dev_mode_users.clear()
