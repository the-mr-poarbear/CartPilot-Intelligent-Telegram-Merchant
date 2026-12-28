import html

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.types import Message

from app.core.permissions import Permission
from app.schemas.user import AuthContext

router = Router(name="common")


@router.message(CommandStart())
async def cmd_start(message: Message, auth: AuthContext) -> None:
    """Welcome new and returning users."""
    display_name = html.escape(auth.firstname or "there")
    lines = [
        f"Welcome to <b>CartPilot</b>, {display_name}!",
        "<i>An Intelligent Merchant for Telegram.</i>",
        "",
        f"Your account is active with role: <code>{auth.role.value}</code>.",
        "Use /help to see available commands.",
    ]
    await message.answer("\n".join(lines))


@router.message(Command("help"))
async def cmd_help(message: Message, auth: AuthContext) -> None:
    """Show commands available for the caller's role."""
    lines = [
        "<b>CartPilot Commands</b>",
        "/start — Register and greet CartPilot",
        "/help — Show available commands",
        "/myrole — Show your Telegram ID and current role",
        "",
        "<b>Catalog</b>",
        "/categories [parent_id] — Browse categories",
        "/category &lt;id&gt; — View category details and attributes",
        "/products [keyword] — Search active products",
        "/product &lt;id&gt; — View product details",
    ]
    if auth.has_permission(Permission.MANAGE_CATEGORIES):
        lines.extend(
            [
                "",
                "<b>Catalog Admin</b>",
                "/addcategory &lt;name&gt; | [desc] | [parent_id]",
                "/addattr &lt;cat_id&gt; | &lt;name&gt; | &lt;type&gt; | [req] | [filt] | [unit]",
            ]
        )
    if auth.has_permission(Permission.MANAGE_PRODUCTS):
        lines.extend(
            [
                "/addproduct &lt;cat_id&gt; | &lt;name&gt; | &lt;price&gt; | &lt;stock&gt; | "
                "[desc] | [k=v]",
                "/archiveproduct &lt;id&gt; — Archive a product",
            ]
        )
    if auth.has_permission(Permission.MANAGE_INVENTORY):
        lines.append("/setstock &lt;id&gt; &lt;set|increase|decrease&gt; &lt;qty&gt;")
    if auth.has_permission(Permission.VIEW_ADMINS):
        lines.extend(["", "<b>Administration</b>", "/admins — List staff accounts"])
    if auth.has_permission(Permission.MANAGE_ADMINS):
        lines.extend(
            [
                "/addadmin &lt;telegram_id&gt; [admin|support] — Grant staff role",
                "/removeadmin &lt;telegram_id&gt; — Revoke staff role",
            ]
        )
    lines.extend(
        [
            "",
            "<i>AI shopping and natural-language admin features "
            "will be enabled in upcoming phases.</i>",
        ]
    )
    await message.answer("\n".join(lines))


@router.message(Command("myrole"))
async def cmd_myrole(message: Message, auth: AuthContext) -> None:
    """Return the authenticated caller's Telegram ID, role, and account status."""
    status_label = "active" if auth.is_active else "inactive"
    lines = [
        "<b>Your Account</b>",
        f"Telegram ID: <code>{auth.telegram_id}</code>",
        f"Role: <code>{auth.role.value}</code>",
        f"Status: <code>{status_label}</code>",
    ]
    await message.answer("\n".join(lines))


@router.message(F.text & ~F.text.startswith("/"))
async def fallback_text_handler(message: Message) -> None:
    """Temporary Phase 1 placeholder before LangGraph agents are added in Phases 3 & 5."""
    await message.answer(
        "CartPilot Phase 1 (Foundation) is active. "
        "Natural-language shopping and admin conversations will arrive in upcoming phases. "
        "Use /help to see available commands."
    )
