import logging

from aiogram import Bot
from aiogram.types import BotCommand, BotCommandScopeChat, BotCommandScopeDefault
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bot import messages as msg
from app.core.permissions import STAFF_ROLES, Permission, get_role_permissions
from app.models.enums import UserRole
from app.repositories.user_repository import UserRepository

logger = logging.getLogger(__name__)

_CUSTOMER_COMMANDS: tuple[str, ...] = (
    "start",
    "help",
    "categories",
    "products",
    "orders",
    "paymentinfo",
    "pay",
    "reset",
    "myrole",
)


def commands_for_role(role: UserRole) -> list[BotCommand]:
    """Build the Telegram '/' autocomplete menu appropriate for ``role``."""
    perms = get_role_permissions(role)
    names: list[str] = list(_CUSTOMER_COMMANDS)

    if role in STAFF_ROLES:
        names.append("mode")
    if Permission.VIEW_TICKETS in perms:
        names.append("tickets")
    if Permission.VIEW_PAYMENTS in perms:
        names.append("pendingpayments")
    if Permission.MANAGE_CATEGORIES in perms:
        names.extend(["addcategory", "addattr"])
    if Permission.MANAGE_PRODUCTS in perms:
        names.extend(
            [
                "addproduct",
                "setstock",
                "archiveproduct",
                "csvtemplate",
                "exportcategories",
                "exportattrs",
                "exportproducts",
            ]
        )
    if Permission.VIEW_ADMINS in perms:
        names.append("admins")
    if Permission.MANAGE_ADMINS in perms:
        names.extend(["addadmin", "removeadmin", "setcard"])
    if role == UserRole.OWNER:
        names.extend(["dev", "dadev"])

    return [BotCommand(command=name, description=msg.BOT_COMMANDS[name]) for name in names]


async def sync_bot_commands_for_user(
    bot: Bot | None,
    telegram_id: int,
    role: UserRole,
) -> None:
    """Apply or clear a user-specific Telegram command menu based on DB role."""
    if bot is None:
        return
    scope = BotCommandScopeChat(chat_id=telegram_id)
    try:
        if role == UserRole.CUSTOMER:
            await bot.delete_my_commands(scope=scope)
        else:
            await bot.set_my_commands(commands_for_role(role), scope=scope)
    except Exception:
        logger.warning(
            "Failed to sync Telegram command menu for user",
            extra={"telegram_id": telegram_id, "role": role.value},
            exc_info=True,
        )


async def sync_all_bot_commands(
    bot: Bot | None,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """Sync default customer menu and per-chat menus for all active staff accounts."""
    if bot is None:
        return
    try:
        await bot.set_my_commands(
            commands_for_role(UserRole.CUSTOMER),
            scope=BotCommandScopeDefault(),
        )
    except Exception:
        logger.warning("Failed to set default Telegram command menu", exc_info=True)
        return

    async with session_factory() as session:
        staff = await UserRepository(session).list_by_roles(list(STAFF_ROLES))

    for user in staff:
        if user.is_active:
            await sync_bot_commands_for_user(bot, user.telegram_id, user.role)
    logger.info("Synced Telegram bot command menus", extra={"staff_count": len(staff)})
