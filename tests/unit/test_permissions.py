from app.core.permissions import Permission, has_permission
from app.models.enums import UserRole


def test_customer_cannot_access_admin_permissions() -> None:
    forbidden = [
        Permission.MANAGE_CATEGORIES,
        Permission.MANAGE_PRODUCTS,
        Permission.MANAGE_INVENTORY,
        Permission.MANAGE_ORDERS,
        Permission.VERIFY_PAYMENTS,
        Permission.VIEW_PAYMENTS,
        Permission.VIEW_SALES_REPORTS,
        Permission.VIEW_TICKETS,
        Permission.MANAGE_TICKETS,
        Permission.VIEW_ADMINS,
        Permission.MANAGE_ADMINS,
    ]
    for perm in forbidden:
        assert not has_permission(UserRole.CUSTOMER, perm)


def test_support_can_handle_tickets_but_not_payments_or_admins() -> None:
    assert has_permission(UserRole.SUPPORT, Permission.VIEW_TICKETS)
    assert has_permission(UserRole.SUPPORT, Permission.MANAGE_TICKETS)
    assert has_permission(UserRole.SUPPORT, Permission.VIEW_ORDERS)
    assert not has_permission(UserRole.SUPPORT, Permission.VERIFY_PAYMENTS)
    assert not has_permission(UserRole.SUPPORT, Permission.MANAGE_PRODUCTS)
    assert not has_permission(UserRole.SUPPORT, Permission.MANAGE_ADMINS)


def test_admin_cannot_manage_admins() -> None:
    assert has_permission(UserRole.ADMIN, Permission.MANAGE_PRODUCTS)
    assert has_permission(UserRole.ADMIN, Permission.VERIFY_PAYMENTS)
    assert has_permission(UserRole.ADMIN, Permission.VIEW_ADMINS)
    assert not has_permission(UserRole.ADMIN, Permission.MANAGE_ADMINS)


def test_owner_has_all_permissions() -> None:
    for perm in Permission:
        assert has_permission(UserRole.OWNER, perm)
