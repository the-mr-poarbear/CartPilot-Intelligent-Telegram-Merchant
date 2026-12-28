from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.core.permissions import Permission
from app.models.enums import UserRole


class AuthContext(BaseModel):
    """Authenticated caller identity derived exclusively from Telegram user ID."""

    model_config = ConfigDict(frozen=True)

    user_id: int
    telegram_id: int
    username: str | None = None
    firstname: str = ""
    lastname: str | None = None
    role: UserRole
    is_active: bool
    permissions: frozenset[Permission]

    def has_permission(self, permission: Permission) -> bool:
        return self.is_active and permission in self.permissions


class UserCreate(BaseModel):
    """Input for creating a user record."""

    telegram_id: int = Field(gt=0)
    username: str | None = Field(default=None, max_length=64)
    firstname: str = Field(default="", max_length=128)
    lastname: str | None = Field(default=None, max_length=128)
    phone_number: str | None = Field(default=None, max_length=32)
    role: UserRole = UserRole.CUSTOMER
    is_active: bool = True


class UserProfileUpdate(BaseModel):
    """Self-service customer profile fields."""

    firstname: str | None = Field(default=None, max_length=128)
    lastname: str | None = Field(default=None, max_length=128)
    phone_number: str | None = Field(default=None, max_length=32)


class AdminRoleChange(BaseModel):
    """Validated input for adding/updating an administrator role."""

    target_telegram_id: int = Field(gt=0)
    role: UserRole


class UserRead(BaseModel):
    """Serialized representation of a user."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    telegram_id: int
    username: str | None
    firstname: str
    lastname: str | None
    phone_number: str | None
    role: UserRole
    is_active: bool
    created_at: datetime
    updated_at: datetime
