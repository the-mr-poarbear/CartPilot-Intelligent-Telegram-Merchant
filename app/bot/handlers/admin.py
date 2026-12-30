import html

from aiogram import Router
from aiogram.filters import Command, CommandObject
from aiogram.types import Message

from app.bot import messages as msg
from app.bot.commands import sync_bot_commands_for_user
from app.bot.filters.role import HasPermissionFilter
from app.core.exceptions import CartPilotError
from app.core.permissions import Permission
from app.models.enums import UserRole
from app.schemas.user import AuthContext
from app.services.auth_service import AuthService

router = Router(name="admin")

_DENIED_MESSAGE = msg.PERMISSION_DENIED


def _parse_telegram_id(raw: str) -> int | None:
    cleaned = raw.strip()
    if not cleaned.isdigit():
        return None
    value = int(cleaned)
    return value if value > 0 else None


@router.message(Command("addadmin"), HasPermissionFilter(Permission.MANAGE_ADMINS))
async def cmd_addadmin(
    message: Message,
    command: CommandObject,
    auth: AuthContext,
    auth_service: AuthService,
) -> None:
    """Grant ``admin`` or ``support`` role to a Telegram user ID (owner only)."""
    args = (command.args or "").split()
    if not args or len(args) > 2:
        await message.answer(msg.ADDADMIN_USAGE)
        return

    target_id = _parse_telegram_id(args[0])
    if target_id is None:
        await message.answer(msg.ADDADMIN_INVALID_ID)
        return

    role_name = args[1].lower() if len(args) == 2 else UserRole.ADMIN.value
    try:
        role = UserRole(role_name)
    except ValueError:
        await message.answer(msg.ADDADMIN_INVALID_ROLE)
        return

    try:
        user = await auth_service.add_admin(auth, target_telegram_id=target_id, role=role)
    except CartPilotError as exc:
        await message.answer(html.escape(exc.message))
        return

    await sync_bot_commands_for_user(getattr(message, "bot", None), user.telegram_id, user.role)
    await message.answer(
        msg.ADDADMIN_SUCCESS.format(telegram_id=user.telegram_id, role=user.role.value)
    )


@router.message(Command("addadmin"))
async def cmd_addadmin_denied(message: Message) -> None:
    await message.answer(_DENIED_MESSAGE)


@router.message(Command("removeadmin"), HasPermissionFilter(Permission.MANAGE_ADMINS))
async def cmd_removeadmin(
    message: Message,
    command: CommandObject,
    auth: AuthContext,
    auth_service: AuthService,
) -> None:
    """Revoke staff role from a Telegram user ID (owner only)."""
    args = (command.args or "").split()
    if len(args) != 1:
        await message.answer(msg.REMOVEADMIN_USAGE)
        return

    target_id = _parse_telegram_id(args[0])
    if target_id is None:
        await message.answer(msg.ADDADMIN_INVALID_ID)
        return

    try:
        user = await auth_service.remove_admin(auth, target_telegram_id=target_id)
    except CartPilotError as exc:
        await message.answer(html.escape(exc.message))
        return

    await sync_bot_commands_for_user(getattr(message, "bot", None), user.telegram_id, user.role)
    await message.answer(
        msg.REMOVEADMIN_SUCCESS.format(telegram_id=user.telegram_id, role=user.role.value)
    )


@router.message(Command("removeadmin"))
async def cmd_removeadmin_denied(message: Message) -> None:
    await message.answer(_DENIED_MESSAGE)


@router.message(Command("admins"), HasPermissionFilter(Permission.VIEW_ADMINS))
async def cmd_admins(
    message: Message,
    auth: AuthContext,
    auth_service: AuthService,
) -> None:
    """List all staff accounts (owner, admin, support)."""
    try:
        staff = await auth_service.list_admins(auth)
    except CartPilotError as exc:
        await message.answer(html.escape(exc.message))
        return

    if not staff:
        await message.answer(msg.ADMINS_EMPTY)
        return

    lines = [msg.ADMINS_TITLE]
    for user in staff:
        username_part = f" (@{html.escape(user.username)})" if user.username else ""
        status_part = "" if user.is_active else msg.ADMINS_INACTIVE_TAG
        lines.append(
            f"• <code>{user.telegram_id}</code>{username_part} — "
            f"<code>{user.role.value}</code>{status_part}"
        )
    await message.answer("\n".join(lines))


@router.message(Command("admins"))
async def cmd_admins_denied(message: Message) -> None:
    await message.answer(_DENIED_MESSAGE)
