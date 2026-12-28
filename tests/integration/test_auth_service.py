import pytest

from app.core.exceptions import (
    AuthenticationError,
    AuthorizationError,
    ConflictError,
    NotFoundError,
    ValidationError,
)
from app.core.permissions import Permission
from app.models.enums import UserRole
from app.repositories.user_repository import UserRepository
from app.services.auth_service import AuthService


async def test_first_interaction_registers_customer(auth_service: AuthService) -> None:
    auth = await auth_service.authenticate_telegram_user(
        telegram_id=100001,
        username="alice",
        firstname="Alice",
        lastname="Smith",
    )

    assert auth.telegram_id == 100001
    assert auth.role == UserRole.CUSTOMER
    assert auth.is_active is True
    assert not auth.has_permission(Permission.MANAGE_PRODUCTS)


async def test_username_change_does_not_affect_identity_or_role(
    auth_service: AuthService,
) -> None:
    await auth_service.ensure_owner_exists(200001)
    first = await auth_service.authenticate_telegram_user(
        telegram_id=200001,
        username="original_name",
        firstname="Owner",
    )
    second = await auth_service.authenticate_telegram_user(
        telegram_id=200001,
        username="completely_different",
        firstname="NewName",
    )

    assert second.user_id == first.user_id
    assert second.role == UserRole.OWNER
    assert second.username == "completely_different"


async def test_owner_bootstrap_is_idempotent(auth_service: AuthService) -> None:
    owner_one = await auth_service.ensure_owner_exists(300001)
    owner_two = await auth_service.ensure_owner_exists(300001)

    assert owner_one.id == owner_two.id
    assert owner_two.role == UserRole.OWNER
    assert owner_two.is_active is True


async def test_owner_can_add_and_remove_admin_and_access_is_revoked_immediately(
    auth_service: AuthService,
) -> None:
    await auth_service.ensure_owner_exists(400001)
    owner = await auth_service.authenticate_telegram_user(telegram_id=400001, firstname="Boss")

    await auth_service.add_admin(owner, target_telegram_id=400002, role=UserRole.ADMIN)
    admin_auth = await auth_service.authenticate_telegram_user(
        telegram_id=400002,
        firstname="Staff",
    )
    assert admin_auth.role == UserRole.ADMIN
    assert admin_auth.has_permission(Permission.MANAGE_PRODUCTS)

    # Admin cannot add another admin (owner only).
    with pytest.raises(AuthorizationError):
        await auth_service.add_admin(admin_auth, target_telegram_id=400003, role=UserRole.SUPPORT)

    # Owner removes admin -> next authentication immediately reflects customer role.
    await auth_service.remove_admin(owner, target_telegram_id=400002)
    demoted_auth = await auth_service.authenticate_telegram_user(
        telegram_id=400002,
        firstname="Staff",
    )
    assert demoted_auth.role == UserRole.CUSTOMER
    assert not demoted_auth.has_permission(Permission.MANAGE_PRODUCTS)


async def test_customer_and_support_cannot_manage_admins(auth_service: AuthService) -> None:
    await auth_service.ensure_owner_exists(500001)
    owner = await auth_service.authenticate_telegram_user(telegram_id=500001, firstname="Owner")
    customer = await auth_service.authenticate_telegram_user(
        telegram_id=500002,
        firstname="Buyer",
    )
    await auth_service.add_admin(owner, target_telegram_id=500003, role=UserRole.SUPPORT)
    support = await auth_service.authenticate_telegram_user(
        telegram_id=500003,
        firstname="Helper",
    )

    with pytest.raises(AuthorizationError):
        await auth_service.add_admin(customer, target_telegram_id=500004, role=UserRole.ADMIN)
    with pytest.raises(AuthorizationError):
        await auth_service.remove_admin(support, target_telegram_id=500003)
    with pytest.raises(AuthorizationError):
        await auth_service.list_admins(customer)


async def test_add_admin_rejects_invalid_roles_and_self_changes(auth_service: AuthService) -> None:
    await auth_service.ensure_owner_exists(600001)
    owner = await auth_service.authenticate_telegram_user(telegram_id=600001, firstname="Owner")

    with pytest.raises(ValidationError):
        await auth_service.add_admin(owner, target_telegram_id=600002, role=UserRole.OWNER)
    with pytest.raises(ValidationError):
        await auth_service.add_admin(owner, target_telegram_id=600002, role=UserRole.CUSTOMER)
    with pytest.raises(ConflictError):
        await auth_service.remove_admin(owner, target_telegram_id=600001)
    with pytest.raises(NotFoundError):
        await auth_service.remove_admin(owner, target_telegram_id=999999)


async def test_inactive_user_cannot_authenticate(db_session) -> None:  # type: ignore[no-untyped-def]
    repo = UserRepository(db_session)
    service = AuthService(repo)
    user = await repo.create(
        telegram_id=700001,
        firstname="Blocked",
        role=UserRole.ADMIN,
        is_active=False,
    )
    assert user.id > 0

    with pytest.raises(AuthenticationError):
        await service.authenticate_telegram_user(telegram_id=700001, firstname="Blocked")
