from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import UserRole
from app.models.user import User


class UserRepository:
    """Async SQLAlchemy repository for ``User`` entities."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, user_id: int) -> User | None:
        result = await self._session.execute(select(User).where(User.id == user_id))
        return result.scalar_one_or_none()

    async def get_by_telegram_id(self, telegram_id: int) -> User | None:
        result = await self._session.execute(select(User).where(User.telegram_id == telegram_id))
        return result.scalar_one_or_none()

    async def create(
        self,
        *,
        telegram_id: int,
        username: str | None = None,
        firstname: str = "",
        lastname: str | None = None,
        phone_number: str | None = None,
        role: UserRole = UserRole.CUSTOMER,
        is_active: bool = True,
    ) -> User:
        user = User(
            telegram_id=telegram_id,
            username=username,
            firstname=firstname,
            lastname=lastname,
            phone_number=phone_number,
            role=role,
            is_active=is_active,
        )
        self._session.add(user)
        await self._session.flush()
        await self._session.refresh(user)
        return user

    async def update_telegram_profile(
        self,
        user: User,
        *,
        username: str | None,
        firstname: str,
        lastname: str | None,
    ) -> User:
        changed = False
        if user.username != username:
            user.username = username
            changed = True
        if user.firstname != firstname:
            user.firstname = firstname
            changed = True
        if user.lastname != lastname:
            user.lastname = lastname
            changed = True
        if changed:
            await self._session.flush()
            await self._session.refresh(user)
        return user

    async def update_customer_profile(
        self,
        user: User,
        *,
        firstname: str | None = None,
        lastname: str | None = None,
        phone_number: str | None = None,
    ) -> User:
        changed = False
        if firstname is not None and user.firstname != firstname:
            user.firstname = firstname
            changed = True
        if lastname is not None and user.lastname != lastname:
            user.lastname = lastname
            changed = True
        if phone_number is not None and user.phone_number != phone_number:
            user.phone_number = phone_number
            changed = True
        if changed:
            await self._session.flush()
            await self._session.refresh(user)
        return user

    async def update_role(self, user: User, role: UserRole) -> User:
        user.role = role
        await self._session.flush()
        await self._session.refresh(user)
        return user

    async def set_active(self, user: User, is_active: bool) -> User:
        user.is_active = is_active
        await self._session.flush()
        await self._session.refresh(user)
        return user

    async def list_by_roles(self, roles: Sequence[UserRole]) -> list[User]:
        stmt = (
            select(User)
            .where(User.role.in_(roles))
            .order_by(User.role.desc(), User.created_at.asc())
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def list_users(
        self,
        *,
        role: UserRole | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> list[User]:
        stmt = select(User)
        if role is not None:
            stmt = stmt.where(User.role == role)
        stmt = stmt.order_by(User.created_at.desc(), User.id.desc()).limit(limit).offset(offset)
        result = await self._session.execute(stmt)
        return list(result.scalars().all())
