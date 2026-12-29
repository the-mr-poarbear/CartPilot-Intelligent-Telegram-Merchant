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
_TABLE_SEP_RE = re.compile(r"^\|?[\s:|\-]+\|?$")
_CELL_MD_STRIP_RE = re.compile(r"(\*\*|__|`|\*(?=\S)|(?<=\S)\*)")

# Telegram mobile monospace fits ~34 ASCII chars comfortably; RTL text never aligns in <pre>.
_MAX_PRE_TABLE_WIDTH = 34


def _strip_cell_md(cell: str) -> str:
    return _CELL_MD_STRIP_RE.sub("", cell).strip()


def _split_table_row(line: str) -> list[str]:
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|"):
        stripped = stripped[:-1]
    return [_strip_cell_md(cell) for cell in stripped.split("|")]


def _is_table_separator(line: str) -> bool:
    stripped = line.strip()
    if "-" not in stripped or "|" not in stripped:
        return False
    return bool(_TABLE_SEP_RE.match(stripped))


def _has_non_ascii(headers: list[str], rows: list[list[str]]) -> bool:
    for h in headers:
        if not h.isascii():
            return True
    return any(not cell.isascii() for row in rows for cell in row)


def _render_markdown_table(headers: list[str], rows: list[list[str]]) -> str:
    """Render a Markdown table cleanly for Telegram (short ASCII ``<pre>`` or cards)."""
    num_cols = max(len(headers), *(len(r) for r in rows)) if rows else len(headers)
    norm_headers = headers + [""] * (num_cols - len(headers))
    norm_rows = [r + [""] * (num_cols - len(r)) for r in rows]

    widths = [len(h) for h in norm_headers]
    for row in norm_rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))

    total_width = sum(widths) + (3 * (num_cols - 1))
    use_pre = (
        num_cols > 0
        and total_width <= _MAX_PRE_TABLE_WIDTH
        and not _has_non_ascii(norm_headers, norm_rows)
    )
    if use_pre:
        header_line = " | ".join(h.ljust(widths[i]) for i, h in enumerate(norm_headers))
        sep_line = "-+-".join("-" * w for w in widths)
        body_lines = [
            " | ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)) for row in norm_rows
        ]
        table_text = "\n".join([header_line, sep_line, *body_lines])
        return f"<pre>{html.escape(table_text)}</pre>"

    # Wide or RTL/Persian tables wrap/misalign in <pre> -> render clean readable cards.
    cards: list[str] = []
    for row in norm_rows:
        parts = [
            f"<b>{html.escape(norm_headers[i])}</b>: {html.escape(cell)}"
            for i, cell in enumerate(row)
            if cell
        ]
        if parts:
            cards.append("• " + " | ".join(parts))
    return "\n".join(cards)


def _extract_markdown_tables(text: str, stash: object) -> str:
    lines = text.splitlines()
    out: list[str] = []
    i = 0
    while i < len(lines):
        if i + 1 < len(lines) and "|" in lines[i] and _is_table_separator(lines[i + 1]):
            headers = _split_table_row(lines[i])
            i += 2
            rows: list[list[str]] = []
            while i < len(lines) and "|" in lines[i] and lines[i].strip():
                rows.append(_split_table_row(lines[i]))
                i += 1
            rendered = _render_markdown_table(headers, rows)
            out.append(stash(rendered))  # type: ignore[operator]
            continue
        out.append(lines[i])
        i += 1
    return "\n".join(out)


def markdown_to_telegram_html(text: str) -> str:
    """Convert common LLM Markdown (including tables) into safe Telegram HTML.

    Escapes all raw HTML first, protects code blocks and rendered tables from further
    transformation, and avoids leaving confusing ``**``, ``*``, ``#``, or ``|---|`` markers.
    """
    if not text:
        return ""

    placeholders: list[str] = []

    def _stash(html_fragment: str) -> str:
        idx = len(placeholders)
        placeholders.append(html_fragment)
        return f"\x00PH{idx}\x00"

    # 1. Extract fenced code blocks (if a block is purely a Markdown table, render it cleanly!).
    def _replace_fenced(match: re.Match[str]) -> str:
        inner = match.group(1).strip("\n")
        inner_lines = inner.splitlines()
        if (
            len(inner_lines) >= 2
            and "|" in inner_lines[0]
            and _is_table_separator(inner_lines[1])
        ):
            return _extract_markdown_tables(inner, _stash)
        return _stash(f"<pre>{html.escape(inner)}</pre>")

    working = _FENCED_CODE_RE.sub(_replace_fenced, text)

    # 2. Extract and convert Markdown tables into compact <pre> tables or mobile/RTL cards.
    working = _extract_markdown_tables(working, _stash)

    # 3. Extract and escape inline code spans.
    def _replace_inline_code(match: re.Match[str]) -> str:
        return _stash(f"<code>{html.escape(match.group(1))}</code>")

    working = _INLINE_CODE_RE.sub(_replace_inline_code, working)

    # 4. Escape remaining HTML characters so untrusted output can never inject tags.
    working = html.escape(working)

    # 5. Safe http(s) links -> <a>.
    def _replace_link(match: re.Match[str]) -> str:
        label, url = match.group(1), match.group(2)
        return f'<a href="{url}">{label}</a>'

    working = _LINK_RE.sub(_replace_link, working)

    # 6. Headings -> bold line.
    working = _HEADING_RE.sub(r"<b>\1</b>", working)

    # 7. Markdown list bullets (* item / - item) -> clean bullet symbol.
    working = _BULLET_RE.sub("• ", working)

    # 8. Bold and italic.
    working = _BOLD_STAR_RE.sub(r"<b>\1</b>", working)
    working = _BOLD_UNDER_RE.sub(r"<b>\1</b>", working)
    working = _ITALIC_STAR_RE.sub(r"<i>\1</i>", working)

    # 9. Restore stashed code blocks/spans/tables.
    for idx, fragment in enumerate(placeholders):
        working = working.replace(f"\x00PH{idx}\x00", fragment)

    return working
