from app.bot.formatting import markdown_to_telegram_html


def test_markdown_converted_to_safe_telegram_html() -> None:
    raw = (
        "### Headphones\n"
        "- **Pilot Buds** — *Wireless*\n"
        "* Price: `2,500,000`\n"
        "See [docs](https://example.com) and ignore <script>alert(1)</script>\n"
        "```python\n"
        "x = 1 * 2\n"
        "```"
    )
    rendered = markdown_to_telegram_html(raw)

    assert "<b>Headphones</b>" in rendered
    assert "• <b>Pilot Buds</b> — <i>Wireless</i>" in rendered
    assert "• Price: <code>2,500,000</code>" in rendered
    assert '<a href="https://example.com">docs</a>' in rendered
    assert "<script>" not in rendered
    assert "&lt;script&gt;" in rendered
    assert "<pre>x = 1 * 2</pre>" in rendered
    assert "**" not in rendered
    assert "###" not in rendered


def test_javascript_link_is_not_turned_into_anchor() -> None:
    raw = "[click](javascript:alert(1))"
    rendered = markdown_to_telegram_html(raw)
    assert "<a " not in rendered
