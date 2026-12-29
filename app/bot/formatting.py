import html
import re

_FENCED_CODE_RE = re.compile(r"```(?:\w+)?\n?(.*?)```", re.DOTALL)
_INLINE_CODE_RE = re.compile(r"`([^`\n]+)`")
_LINK_RE = re.compile(r"\[([^\]]+)\]\((https?://[^\s)]+)\)")
_HEADING_RE = re.compile(r"^#{1,6}\s+(.+)$", re.MULTILINE)
_BULLET_RE = re.compile(r"^[ \t]*[-*]\s+", re.MULTILINE)
_BOLD_STAR_RE = re.compile(r"\*\*(.+?)\*\*", re.DOTALL)
_BOLD_UNDER_RE = re.compile(r"__(.+?)__", re.DOTALL)
_ITALIC_STAR_RE = re.compile(r"(?<!\*)\*(?!\s)([^*\n]+?)(?<!\s)\*(?!\*)")


def markdown_to_telegram_html(text: str) -> str:
    """Convert common LLM Markdown into safe Telegram HTML.

    Escapes all raw HTML first, protects code blocks from further transformation,
    and avoids leaving confusing ``**``, ``*``, or ``#`` markers in chat replies.
    """
    if not text:
        return ""

    placeholders: list[str] = []

    def _stash(html_fragment: str) -> str:
        idx = len(placeholders)
        placeholders.append(html_fragment)
        return f"\x00PH{idx}\x00"

    # 1. Extract and escape fenced code blocks before inline formatting.
    def _replace_fenced(match: re.Match[str]) -> str:
        code = html.escape(match.group(1).strip("\n"))
        return _stash(f"<pre>{code}</pre>")

    working = _FENCED_CODE_RE.sub(_replace_fenced, text)

    # 2. Extract and escape inline code spans.
    def _replace_inline_code(match: re.Match[str]) -> str:
        return _stash(f"<code>{html.escape(match.group(1))}</code>")

    working = _INLINE_CODE_RE.sub(_replace_inline_code, working)

    # 3. Escape remaining HTML characters so untrusted output can never inject tags.
    working = html.escape(working)

    # 4. Safe http(s) links -> <a>.
    def _replace_link(match: re.Match[str]) -> str:
        label, url = match.group(1), match.group(2)
        return f'<a href="{url}">{label}</a>'

    working = _LINK_RE.sub(_replace_link, working)

    # 5. Headings -> bold line.
    working = _HEADING_RE.sub(r"<b>\1</b>", working)

    # 6. Markdown list bullets (* item / - item) -> clean bullet symbol.
    working = _BULLET_RE.sub("• ", working)

    # 7. Bold and italic.
    working = _BOLD_STAR_RE.sub(r"<b>\1</b>", working)
    working = _BOLD_UNDER_RE.sub(r"<b>\1</b>", working)
    working = _ITALIC_STAR_RE.sub(r"<i>\1</i>", working)

    # 8. Restore stashed code blocks/spans.
    for idx, fragment in enumerate(placeholders):
        working = working.replace(f"\x00PH{idx}\x00", fragment)

    return working
