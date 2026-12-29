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


def test_compact_markdown_table_renders_as_aligned_pre() -> None:
    raw = (
        "| ID | Name | Stock |\n"
        "| -- | ---- | ----- |\n"
        "| 1  | Buds | 10    |\n"
        "| 2  | Amp  | 5     |"
    )
    rendered = markdown_to_telegram_html(raw)
    assert "<pre>" in rendered
    assert "ID | Name | Stock" in rendered
    assert "---+------+------" in rendered
    assert "1  | Buds | 10" in rendered


def test_wide_markdown_table_renders_as_mobile_friendly_cards() -> None:
    raw = (
        "| Product Name | Category Name | Price (Tomans) | Inventory |\n"
        "| --- | --- | --- | --- |\n"
        "| Wireless Gaming Headset Pro | Gaming Accessories | 2,500,000 | 50 |"
    )
    rendered = markdown_to_telegram_html(raw)
    assert "<pre>" not in rendered
    assert "<b>Product Name</b>: Wireless Gaming Headset Pro" in rendered
    assert "<b>Price (Tomans)</b>: 2,500,000" in rendered


def test_persian_and_fenced_tables_render_as_clean_cards() -> None:
    raw = (
        "```\n"
        "| ID | نام | قیمت |\n"
        "| --- | --- | --- |\n"
        "| 2 | **لپتاپ ایسوز** | 200,000,000 |\n"
        "```"
    )
    rendered = markdown_to_telegram_html(raw)
    assert "<pre>" not in rendered
    assert "<b>نام</b>: لپتاپ ایسوز" in rendered
    assert "<b>قیمت</b>: 200,000,000" in rendered
    assert "**" not in rendered
