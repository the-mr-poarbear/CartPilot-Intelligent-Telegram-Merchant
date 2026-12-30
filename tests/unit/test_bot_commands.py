import re
from unittest.mock import AsyncMock

from aiogram.types import BotCommandScopeChat, BotCommandScopeDefault
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bot.commands import (
    commands_for_role,
    sync_all_bot_commands,
    sync_bot_commands_for_user,
)
from app.models.enums import UserRole
from app.repositories.user_repository import UserRepository
from app.services.auth_service import AuthService

_VALID_CMD_RE = re.compile(r"^[a-z0-9_]{1,32}$")


def test_role_command_menus_are_valid_and_scoped() -> None:
    for role in UserRole:
        cmds = commands_for_role(role)
        assert len(cmds) <= 100
        seen: set[str] = set()
        for cmd in cmds:
            assert _VALID_CMD_RE.match(cmd.command), f"Invalid command name: {cmd.command}"
            assert 1 <= len(cmd.description) <= 256
            assert cmd.command not in seen
            seen.add(cmd.command)

    cust = {c.command for c in commands_for_role(UserRole.CUSTOMER)}
    supp = {c.command for c in commands_for_role(UserRole.SUPPORT)}
    adm = {c.command for c in commands_for_role(UserRole.ADMIN)}
    own = {c.command for c in commands_for_role(UserRole.OWNER)}

    assert {"start", "categories", "products", "orders", "reset"}.issubset(cust)
    assert {"tickets", "addproduct", "pendingpayments", "addadmin", "dev"}.isdisjoint(cust)

    assert {"tickets", "mode"}.issubset(supp)
    assert {"addproduct", "pendingpayments", "addadmin", "dev"}.isdisjoint(supp)

    assert {"addproduct", "pendingpayments", "exportproducts", "admins"}.issubset(adm)
    assert {"addadmin", "removeadmin", "setcard", "dev", "dadev"}.isdisjoint(adm)

    assert {"addadmin", "removeadmin", "setcard", "dev", "dadev"}.issubset(own)


async def test_sync_bot_commands_for_user_and_demotion_and_error_safety() -> None:
    bot = AsyncMock()

    await sync_bot_commands_for_user(bot, 1001, UserRole.OWNER)
    bot.set_my_commands.assert_awaited_once()
    kwargs = bot.set_my_commands.await_args.kwargs
    assert isinstance(kwargs["scope"], BotCommandScopeChat)
    assert kwargs["scope"].chat_id == 1001

    await sync_bot_commands_for_user(bot, 1001, UserRole.CUSTOMER)
    bot.delete_my_commands.assert_awaited_once()
    del_kwargs = bot.delete_my_commands.await_args.kwargs
    assert isinstance(del_kwargs["scope"], BotCommandScopeChat)
    assert del_kwargs["scope"].chat_id == 1001

    # Telegram error (e.g. staff hasn't started bot yet) must not raise
    bot.set_my_commands.side_effect = RuntimeError("chat not found")
    await sync_bot_commands_for_user(bot, 9999, UserRole.ADMIN)


async def test_sync_all_bot_commands_sets_default_and_staff_scopes(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        auth_s = AuthService(UserRepository(session))
        await auth_s.ensure_owner_exists(810001)
        owner = await auth_s.authenticate_telegram_user(telegram_id=810001, firstname="Owner")
        await auth_s.add_admin(owner, target_telegram_id=810002, role=UserRole.SUPPORT)
        await auth_s.authenticate_telegram_user(telegram_id=810099, firstname="Customer")
        await session.commit()

    bot = AsyncMock()
    await sync_all_bot_commands(bot, session_factory)

    scopes = [call.kwargs["scope"] for call in bot.set_my_commands.await_args_list]
    assert isinstance(scopes[0], BotCommandScopeDefault)
    chat_ids = {s.chat_id for s in scopes if isinstance(s, BotCommandScopeChat)}
    assert chat_ids == {810001, 810002}
