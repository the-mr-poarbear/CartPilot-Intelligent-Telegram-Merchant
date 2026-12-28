from aiogram.filters import BaseFilter
from aiogram.types import TelegramObject

from app.core.permissions import Permission
from app.models.enums import UserRole
from app.schemas.user import AuthContext


class HasRoleFilter(BaseFilter):
    """Allow updates only from authenticated users holding one of ``roles``."""

    def __init__(self, *roles: UserRole) -> None:
        self._roles = frozenset(roles)

    async def __call__(self, event: TelegramObject, auth: AuthContext | None = None) -> bool:
        return auth is not None and auth.is_active and auth.role in self._roles


class HasPermissionFilter(BaseFilter):
    """Allow updates only from authenticated users holding ``permission``."""

    def __init__(self, permission: Permission) -> None:
        self._permission = permission

    async def __call__(self, event: TelegramObject, auth: AuthContext | None = None) -> bool:
        return auth is not None and auth.has_permission(self._permission)
