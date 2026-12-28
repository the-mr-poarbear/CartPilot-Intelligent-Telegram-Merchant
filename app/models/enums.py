from enum import StrEnum


class UserRole(StrEnum):
    """Application user roles."""

    CUSTOMER = "customer"
    SUPPORT = "support"
    ADMIN = "admin"
    OWNER = "owner"


class CategoryArgDataType(StrEnum):
    """Supported data types for dynamic category attributes."""

    STRING = "string"
    INTEGER = "integer"
    DECIMAL = "decimal"
    BOOLEAN = "boolean"


class OrderState(StrEnum):
    """Explicit lifecycle states for customer orders."""

    PENDING = "pending"
    AWAITING_PAYMENT = "awaiting_payment"
    PAYMENT_SUBMITTED = "payment_submitted"
    CONFIRMED = "confirmed"
    PROCESSING = "processing"
    SHIPPED = "shipped"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"


ALLOWED_ORDER_TRANSITIONS: dict[OrderState, frozenset[OrderState]] = {
    OrderState.PENDING: frozenset({OrderState.AWAITING_PAYMENT, OrderState.CANCELLED}),
    OrderState.AWAITING_PAYMENT: frozenset({OrderState.PAYMENT_SUBMITTED, OrderState.CANCELLED}),
    OrderState.PAYMENT_SUBMITTED: frozenset(
        {OrderState.CONFIRMED, OrderState.AWAITING_PAYMENT, OrderState.CANCELLED}
    ),
    OrderState.CONFIRMED: frozenset({OrderState.PROCESSING, OrderState.CANCELLED}),
    OrderState.PROCESSING: frozenset({OrderState.SHIPPED, OrderState.CANCELLED}),
    OrderState.SHIPPED: frozenset({OrderState.DELIVERED}),
    OrderState.DELIVERED: frozenset(),
    OrderState.CANCELLED: frozenset(),
}


class PaymentStatus(StrEnum):
    """Payment verification statuses."""

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class TicketStatus(StrEnum):
    """Human-support ticket lifecycle statuses."""

    OPEN = "open"
    ASSIGNED = "assigned"
    RESOLVED = "resolved"

