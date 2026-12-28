from enum import StrEnum

from app.models.enums import UserRole


class Permission(StrEnum):
    """Fine-grained backend permissions enforced independently of any LLM."""

    # Customer self-service
    BROWSE_CATALOG = "browse_catalog"
    PLACE_ORDER = "place_order"
    VIEW_OWN_ORDERS = "view_own_orders"
    SUBMIT_PAYMENT = "submit_payment"
    CREATE_TICKET = "create_ticket"
    UPDATE_OWN_PROFILE = "update_own_profile"

    # Support operations
    VIEW_TICKETS = "view_tickets"
    MANAGE_TICKETS = "manage_tickets"
    VIEW_ORDERS = "view_orders"
    VIEW_CUSTOMERS = "view_customers"

    # Catalog & commerce admin operations
    MANAGE_CATEGORIES = "manage_categories"
    MANAGE_PRODUCTS = "manage_products"
    MANAGE_INVENTORY = "manage_inventory"
    MANAGE_ORDERS = "manage_orders"
    VIEW_PAYMENTS = "view_payments"
    VERIFY_PAYMENTS = "verify_payments"
    VIEW_SALES_REPORTS = "view_sales_reports"
    VIEW_ADMINS = "view_admins"

    # Owner-only operations
    MANAGE_ADMINS = "manage_admins"


_CUSTOMER_PERMISSIONS: frozenset[Permission] = frozenset(
    {
        Permission.BROWSE_CATALOG,
        Permission.PLACE_ORDER,
        Permission.VIEW_OWN_ORDERS,
        Permission.SUBMIT_PAYMENT,
        Permission.CREATE_TICKET,
        Permission.UPDATE_OWN_PROFILE,
    }
)

_SUPPORT_PERMISSIONS: frozenset[Permission] = _CUSTOMER_PERMISSIONS | frozenset(
    {
        Permission.VIEW_TICKETS,
        Permission.MANAGE_TICKETS,
        Permission.VIEW_ORDERS,
        Permission.VIEW_CUSTOMERS,
    }
)

_ADMIN_PERMISSIONS: frozenset[Permission] = _SUPPORT_PERMISSIONS | frozenset(
    {
        Permission.MANAGE_CATEGORIES,
        Permission.MANAGE_PRODUCTS,
        Permission.MANAGE_INVENTORY,
        Permission.MANAGE_ORDERS,
        Permission.VIEW_PAYMENTS,
        Permission.VERIFY_PAYMENTS,
        Permission.VIEW_SALES_REPORTS,
        Permission.VIEW_ADMINS,
    }
)

_OWNER_PERMISSIONS: frozenset[Permission] = _ADMIN_PERMISSIONS | frozenset(
    {
        Permission.MANAGE_ADMINS,
    }
)

ROLE_PERMISSIONS: dict[UserRole, frozenset[Permission]] = {
    UserRole.CUSTOMER: _CUSTOMER_PERMISSIONS,
    UserRole.SUPPORT: _SUPPORT_PERMISSIONS,
    UserRole.ADMIN: _ADMIN_PERMISSIONS,
    UserRole.OWNER: _OWNER_PERMISSIONS,
}

STAFF_ROLES: frozenset[UserRole] = frozenset({UserRole.OWNER, UserRole.ADMIN, UserRole.SUPPORT})
ASSIGNABLE_ADMIN_ROLES: frozenset[UserRole] = frozenset({UserRole.ADMIN, UserRole.SUPPORT})


def get_role_permissions(role: UserRole) -> frozenset[Permission]:
    """Return immutable permission set for a role."""
    return ROLE_PERMISSIONS.get(role, frozenset())


def has_permission(role: UserRole, permission: Permission) -> bool:
    """Check whether a role grants the given permission."""
    return permission in get_role_permissions(role)

