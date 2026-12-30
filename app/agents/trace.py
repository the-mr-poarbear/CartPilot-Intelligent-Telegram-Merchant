import html
import json
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)

MAX_PREVIEW_CHARS = 500
MAX_TRACE_MESSAGE_CHARS = 3900


@dataclass(frozen=True)
class TraceEvent:
    """Single LangGraph node execution event emitted live in dev mode."""

    agent_name: str
    node: str
    step: int
    max_steps: int
    duration_ms: int
    decision: str | None = None
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    tool_results: list[dict[str, Any]] = field(default_factory=list)
    state_delta: list[str] = field(default_factory=list)


TraceCallback = Callable[[TraceEvent], Awaitable[None]]


def _truncate_json(value: Any, max_chars: int = MAX_PREVIEW_CHARS) -> str:
    try:
        rendered = json.dumps(value, ensure_ascii=False, default=str)
    except Exception:
        rendered = str(value)
    if len(rendered) > max_chars:
        return f"{rendered[:max_chars]}… (truncated)"
    return rendered


def is_tool_error_payload(payload: Any) -> bool:
    """Detect whether a tool result payload indicates an error."""
    if not isinstance(payload, dict):
        return False
    return "error" in payload or payload.get("ok") is False


def _render_trace_html(event: TraceEvent, preview_limit: int) -> str:
    lines = [
        f"🛠 <b>Dev Trace</b> · {html.escape(event.agent_name)} "
        f"(step {event.step}/{event.max_steps})",
        f"▶ <b>Node:</b> <code>{html.escape(event.node)}</code> ({event.duration_ms} ms)",
    ]

    if event.decision:
        lines.append(f"<b>Decision:</b> <code>{html.escape(event.decision)}</code>")

    if event.tool_calls:
        for call in event.tool_calls:
            name = html.escape(str(call.get("name", "unknown")))
            args_preview = html.escape(_truncate_json(call.get("args", {}), preview_limit))
            if len(event.tool_calls) > 1:
                lines.append(
                    f"<blockquote expandable><b>Args ({name}):</b> "
                    f"<code>{args_preview}</code></blockquote>"
                )
            else:
                lines.append(
                    f"<blockquote expandable><b>Args:</b> "
                    f"<code>{args_preview}</code></blockquote>"
                )

    if event.tool_results:
        for res in event.tool_results:
            name = html.escape(str(res.get("name", "unknown")))
            status = html.escape(str(res.get("status", "ok")))
            lines.append(f"<b>Tool:</b> <code>{name}</code> → <code>{status}</code>")

    if event.state_delta:
        delta_text = html.escape(", ".join(event.state_delta))
        lines.append(f"<b>State Δ:</b> <code>{delta_text}</code>")

    if event.tool_results:
        for res in event.tool_results:
            name = html.escape(str(res.get("name", "unknown")))
            preview = html.escape(_truncate_json(res.get("result"), preview_limit))
            if len(event.tool_results) > 1:
                lines.append(
                    f"<blockquote expandable><b>Result ({name}):</b> "
                    f"<code>{preview}</code></blockquote>"
                )
            else:
                lines.append(
                    f"<blockquote expandable><b>Result:</b> "
                    f"<code>{preview}</code></blockquote>"
                )

    return "\n".join(lines)


def format_trace_event_html(event: TraceEvent) -> str:
    """Render a TraceEvent as a clean, Telegram-safe HTML message."""
    for limit in (MAX_PREVIEW_CHARS, 250, 120, 40):
        text = _render_trace_html(event, limit)
        if len(text) <= MAX_TRACE_MESSAGE_CHARS:
            return text

    # Last-resort fallback without expandable payload blocks (keeps tags balanced).
    lines = [
        f"🛠 <b>Dev Trace</b> · {html.escape(event.agent_name)} "
        f"(step {event.step}/{event.max_steps})",
        f"▶ <b>Node:</b> <code>{html.escape(event.node)}</code> ({event.duration_ms} ms)",
    ]
    if event.decision:
        lines.append(f"<b>Decision:</b> <code>{html.escape(event.decision[:200])}</code>")
    if event.tool_results:
        summary = ", ".join(
            f"{res.get('name', 'unknown')}={res.get('status', 'ok')}" for res in event.tool_results
        )
        lines.append(f"<b>Tools:</b> <code>{html.escape(summary[:500])}</code>")
    if event.state_delta:
        delta_preview = html.escape(", ".join(event.state_delta)[:500])
        lines.append(f"<b>State Δ:</b> <code>{delta_preview}</code>")
    lines.append("<i>(Payload omitted: message size limit reached)</i>")
    return "\n".join(lines)


async def safe_emit_trace(on_trace: TraceCallback | None, event: TraceEvent) -> None:
    """Invoke trace callback without letting delivery issues disrupt the agent turn."""
    if on_trace is None:
        return
    try:
        await on_trace(event)
    except Exception:
        logger.warning(
            "Failed to emit dev trace event",
            extra={"agent": event.agent_name, "node": event.node, "step": event.step},
            exc_info=True,
        )
