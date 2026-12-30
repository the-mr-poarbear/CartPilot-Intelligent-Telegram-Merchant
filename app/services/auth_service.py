import logging

from app.core.exceptions import (
    AuthenticationError,
    AuthorizationError,
    ConflictError,
    NotFoundError,
    ValidationError,
)
from app.core.permissions import (
    ASSIGNABLE_ADMIN_ROLES,
    STAFF_ROLES,
    Permission,
    get_role_permissions,
    has_permission,
)
from app.models.enums import UserRole
from app.models.user import User
from app.repositories.user_repository import UserRepository
from app.schemas.user import AuthContext, UserProfileUpdate, UserRead

logger = logging.getLogger(__name__)


class AuthService:
    """Deterministic Telegram authentication, owner bootstrap, and RBAC management."""

    def __init__(self, user_repository: UserRepository) -> None:
        self._users = user_repository

    def _build_context(self, user: User) -> AuthContext:
        return AuthContext(
            user_id=user.id,
            telegram_id=user.telegram_id,
            username=user.username,
            firstname=user.firstname,
            lastname=user.lastname,
            role=user.role,
            is_active=user.is_active,
            permissions=get_role_permissions(user.role),
        )

    async def authenticate_telegram_user(
        self,
        *,
        telegram_id: int,
        username: str | None = None,
        firstname: str = "",
        lastname: str | None = None,
    ) -> AuthContext:
        """Authenticate or auto-register a Telegram user strictly by numeric ``telegram_id``.

        Usernames and display names are refreshed only as profile metadata and never
        participate in authentication or authorization.
        """
        if telegram_id <= 0:
            raise AuthenticationError("Invalid Telegram user ID.")

        user = await self._users.get_by_telegram_id(telegram_id)
        if user is None:
            user = await self._users.create(
                telegram_id=telegram_id,
                username=username,
                firstname=firstname,
                lastname=lastname,
                role=UserRole.CUSTOMER,
                is_active=True,
            )
            logger.info(
                "Registered new Telegram customer",
                extra={"user_id": user.id, "telegram_id": user.telegram_id},
            )
        else:
            if not user.is_active:
                logger.warning(
                    "Blocked inactive user authentication attempt",
                    extra={"user_id": user.id, "telegram_id": user.telegram_id},
                )
                raise AuthenticationError("Your account has been deactivated.")

            user = await self._users.update_telegram_profile(
                user,
                username=username,
                firstname=firstname,
                lastname=lastname,
            )

        return self._build_context(user)

    async def ensure_owner_exists(self, owner_telegram_id: int) -> User:
        """Idempotently provision or promote the configured initial owner account."""
        if owner_telegram_id <= 0:
            raise ValidationError("OWNER_TELEGRAM_ID must be a positive integer.")

        user = await self._users.get_by_telegram_id(owner_telegram_id)
        if user is None:
            user = await self._users.create(
                telegram_id=owner_telegram_id,
                firstname="Owner",
                role=UserRole.OWNER,
                is_active=True,
            )
            logger.info(
                "Provisioned initial owner account",
                extra={"user_id": user.id, "telegram_id": user.telegram_id},
            )
            return user

        if user.role != UserRole.OWNER:
            user = await self._users.update_role(user, UserRole.OWNER)
            logger.info(
                "Promoted configured owner account",
                extra={"user_id": user.id, "telegram_id": user.telegram_id},
            )
        if not user.is_active:
            user = await self._users.set_active(user, True)
            logger.info(
                "Reactivated configured owner account",
                extra={"user_id": user.id, "telegram_id": user.telegram_id},
            )
        return user

    @staticmethod
    def authorize(auth: AuthContext, permission: Permission) -> None:
        """Enforce backend authorization independently of any LLM."""
        if not auth.is_active or not has_permission(auth.role, permission):
            logger.warning(
                "Authorization denied",
                extra={
                    "user_id": auth.user_id,
                    "telegram_id": auth.telegram_id,
                    "role": auth.role.value,
                    "permission": permission.value,
                },
            )
            raise AuthorizationError("You do not have permission to perform this action.")

    async def add_admin(
        self,
        actor: AuthContext,
        *,
        target_telegram_id: int,
        role: UserRole = UserRole.ADMIN,
    ) -> User:
        """Grant ``admin`` or ``support`` role to a Telegram user. Owner only."""
        self.authorize(actor, Permission.MANAGE_ADMINS)

        if target_telegram_id <= 0:
            raise ValidationError("Target Telegram ID must be a positive integer.")
        if role not in ASSIGNABLE_ADMIN_ROLES:
            allowed = ", ".join(sorted(r.value for r in ASSIGNABLE_ADMIN_ROLES))
            raise ValidationError(f"Only these staff roles can be assigned: {allowed}.")
        if target_telegram_id == actor.telegram_id:
            raise ConflictError("Owner cannot change their own role via add_admin.")

        target = await self._users.get_by_telegram_id(target_telegram_id)
        if target is None:
            target = await self._users.create(
                telegram_id=target_telegram_id,
                firstname="",
                role=role,
                is_active=True,
            )
        else:
            if target.role == UserRole.OWNER:
                raise ConflictError("Cannot modify an owner account via add_admin.")
            target = await self._users.update_role(target, role)
            if not target.is_active:
                target = await self._users.set_active(target, True)

        logger.info(
            "Admin role assigned",
            extra={
                "actor_telegram_id": actor.telegram_id,
                "target_telegram_id": target_telegram_id,
                "new_role": role.value,
            },
        )
        return target

    async def remove_admin(self, actor: AuthContext, *, target_telegram_id: int) -> User:
        """Revoke staff role and demote user back to ``customer``. Owner only."""
        self.authorize(actor, Permission.MANAGE_ADMINS)

        if target_telegram_id <= 0:
            raise ValidationError("Target Telegram ID must be a positive integer.")
        if target_telegram_id == actor.telegram_id:
            raise ConflictError("Owner cannot remove themselves.")

        target = await self._users.get_by_telegram_id(target_telegram_id)
        if target is None:
            raise NotFoundError(f"No user found with Telegram ID {target_telegram_id}.")
        if target.role == UserRole.OWNER:
            raise ConflictError("Cannot remove an owner account.")
        if target.role == UserRole.CUSTOMER:
            raise ConflictError("User is already a customer.")

        previous_role = target.role.value
        target = await self._users.update_role(target, UserRole.CUSTOMER)
        logger.info(
            "Admin role revoked",
            extra={
                "actor_telegram_id": actor.telegram_id,
                "target_telegram_id": target_telegram_id,
                "previous_role": previous_role,
            },
        )
        return target

    async def list_admins(self, actor: AuthContext) -> list[User]:
        """Return all staff accounts (owner, admin, support)."""
        self.authorize(actor, Permission.VIEW_ADMINS)
        return await self._users.list_by_roles(list(STAFF_ROLES))

    async def list_verifier_telegram_ids(self) -> list[int]:
        """Return numeric Telegram IDs of active staff who can verify payments."""
        staff = await self._users.list_by_roles([UserRole.OWNER, UserRole.ADMIN])
        return [u.telegram_id for u in staff if u.is_active]

    async def list_support_telegram_ids(self) -> list[int]:
        """Return numeric Telegram IDs of active staff who can handle support tickets."""
        staff = await self._users.list_by_roles([UserRole.OWNER, UserRole.ADMIN, UserRole.SUPPORT])
        return [u.telegram_id for u in staff if u.is_active]

    async def get_customers(
        self,
        actor: AuthContext,
        *,
        limit: int = 20,
        offset: int = 0,
    ) -> list[UserRead]:
        """Return paginated customer list for authorized staff."""
        self.authorize(actor, Permission.VIEW_CUSTOMERS)
        safe_limit = max(1, min(limit, 50))
        safe_offset = max(0, offset)
        users = await self._users.list_users(
            role=UserRole.CUSTOMER,
            limit=safe_limit,
            offset=safe_offset,
        )
        return [UserRead.model_validate(u) for u in users]

    async def get_customer_details(self, actor: AuthContext, user_id: int) -> UserRead:
        """Return details for a specific user ID for authorized staff."""
        self.authorize(actor, Permission.VIEW_CUSTOMERS)
        user = await self._users.get_by_id(user_id)
        if user is None:
            raise NotFoundError(f"User {user_id} not found.")
        return UserRead.model_validate(user)

    async def update_own_profile(
        self,
        actor: AuthContext,
        payload: UserProfileUpdate,
    ) -> UserRead:
        """Update the authenticated user's own mutable profile fields."""
        self.authorize(actor, Permission.UPDATE_OWN_PROFILE)
        user = await self._users.get_by_id(actor.user_id)
        if user is None:
            raise NotFoundError("Authenticated user record not found.")

        updated = await self._users.update_customer_profile(
            user,
            firstname=payload.firstname.strip() if payload.firstname is not None else None,
            lastname=payload.lastname.strip() if payload.lastname is not None else None,
            phone_number=payload.phone_number.strip() if payload.phone_number is not None else None,
        )
        return UserRead.model_validate(updated)
