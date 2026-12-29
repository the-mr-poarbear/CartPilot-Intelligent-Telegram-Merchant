import logging
from datetime import datetime
from decimal import Decimal

from app.core.exceptions import (
    InvalidStateTransitionError,
    NotFoundError,
    ValidationError,
)
from app.core.permissions import Permission
from app.models.enums import ALLOWED_ORDER_TRANSITIONS, OrderState
from app.models.order import Order
from app.repositories.order_repository import OrderRepository
from app.repositories.product_repository import ProductRepository
from app.schemas.order import (
    OrderCreate,
    OrderRead,
    OrderStatusRead,
    SalesProductBreakdown,
    SalesReportRead,
)
from app.schemas.user import AuthContext
from app.services.auth_service import AuthService

logger = logging.getLogger(__name__)


class OrderService:
    """Deterministic order lifecycle service.

    All prices, totals, stock checks, snapshots, and state transitions are
    computed and enforced strictly by the backend.
    """

    def __init__(
        self,
        order_repository: OrderRepository,
        product_repository: ProductRepository,
    ) -> None:
        self._orders = order_repository
        self._products = product_repository

    async def place_order(self, actor: AuthContext, payload: OrderCreate) -> OrderRead:
        """Create an order atomically, decrementing inventory using DB prices."""
        AuthService.authorize(actor, Permission.PLACE_ORDER)

        # Idempotency check prevents duplicate orders on retries or double-sends.
        if payload.idempotency_key:
            existing = await self._orders.get_by_idempotency_key(payload.idempotency_key)
            if existing is not None:
                if existing.user_id != actor.user_id:
                    raise ValidationError("Idempotency key belongs to another order.")
                return OrderRead.model_validate(existing)

        # Consolidate duplicate product IDs in the same request in deterministic ID order
        # (sorted locking order prevents deadlocks under concurrent orders on PostgreSQL).
        quantities_by_product: dict[int, int] = {}
        for item in payload.items:
            quantities_by_product[item.product_id] = (
                quantities_by_product.get(item.product_id, 0) + item.quantity
            )

        total_cost = Decimal("0.00")
        order_item_snapshots: list[tuple[int, str, Decimal, int]] = []
        locked_products = []

        for product_id in sorted(quantities_by_product.keys()):
            qty = quantities_by_product[product_id]
            product = await self._products.get_by_id(product_id, for_update=True)
            if product is None or not product.is_active:
                raise NotFoundError(f"Product {product_id} is not available.")
            if product.inventory < qty:
                raise ValidationError(
                    f"Insufficient stock for '{product.name}' (#{product.id}). "
                    f"Requested: {qty}, available: {product.inventory}."
                )

            line_total = product.price * qty
            total_cost += line_total
            order_item_snapshots.append((product.id, product.name, product.price, qty))
            locked_products.append((product, qty))

        # Decrement stock transactionally inside the same DB transaction.
        for product, qty in locked_products:
            product.inventory -= qty

        order = await self._orders.create(
            user_id=actor.user_id,
            state=OrderState.AWAITING_PAYMENT,
            total_cost=total_cost,
            address=payload.address,
            phone_number=payload.phone_number,
            idempotency_key=payload.idempotency_key,
            items=order_item_snapshots,
        )
        logger.info(
            "Order placed",
            extra={
                "order_id": order.id,
                "user_id": actor.user_id,
                "telegram_id": actor.telegram_id,
                "total_cost": str(order.total_cost),
                "item_count": len(order.items),
            },
        )
        return OrderRead.model_validate(order)

    def _check_view_access(self, actor: AuthContext, order: Order) -> None:
        if order.user_id == actor.user_id:
            AuthService.authorize(actor, Permission.VIEW_OWN_ORDERS)
            return
        AuthService.authorize(actor, Permission.VIEW_ORDERS)

    async def get_order(self, actor: AuthContext, order_id: int) -> OrderRead:
        order = await self._orders.get_by_id(order_id)
        if order is None:
            raise NotFoundError(f"Order {order_id} not found.")
        self._check_view_access(actor, order)
        return OrderRead.model_validate(order)

    async def get_order_status(self, actor: AuthContext, order_id: int) -> OrderStatusRead:
        order = await self._orders.get_by_id(order_id)
        if order is None:
            raise NotFoundError(f"Order {order_id} not found.")
        self._check_view_access(actor, order)
        return OrderStatusRead(
            order_id=order.id,
            state=order.state,
            total_cost=order.total_cost,
            updated_at=order.updated_at,
        )

    async def list_own_orders(
        self,
        actor: AuthContext,
        *,
        limit: int = 20,
        offset: int = 0,
    ) -> list[OrderRead]:
        AuthService.authorize(actor, Permission.VIEW_OWN_ORDERS)
        safe_limit = max(1, min(limit, 50))
        safe_offset = max(0, offset)
        orders = await self._orders.list_by_user(
            actor.user_id, limit=safe_limit, offset=safe_offset
        )
        return [OrderRead.model_validate(o) for o in orders]

    async def list_orders(
        self,
        actor: AuthContext,
        *,
        state: OrderState | None = None,
        user_id: int | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> list[OrderRead]:
        """Staff query across all orders with pagination."""
        AuthService.authorize(actor, Permission.VIEW_ORDERS)
        safe_limit = max(1, min(limit, 50))
        safe_offset = max(0, offset)
        orders = await self._orders.list_orders(
            state=state,
            user_id=user_id,
            limit=safe_limit,
            offset=safe_offset,
        )
        return [OrderRead.model_validate(o) for o in orders]

    async def get_sales_report(
        self,
        actor: AuthContext,
        *,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
    ) -> SalesReportRead:
        """Return SQL-calculated sales metrics for the given range."""
        AuthService.authorize(actor, Permission.VIEW_SALES_REPORTS)
        if date_from is not None and date_to is not None and date_from > date_to:
            raise ValidationError("date_from cannot be after date_to.")

        summary = await self._orders.get_sales_summary(date_from=date_from, date_to=date_to)
        top_products = [
            SalesProductBreakdown(**row)
            for row in summary["top_products"]  # type: ignore[union-attr]
        ]
        return SalesReportRead(
            date_from=date_from,
            date_to=date_to,
            total_orders=int(summary["total_orders"]),  # type: ignore[arg-type]
            revenue_orders=int(summary["revenue_orders"]),  # type: ignore[arg-type]
            total_revenue=summary["total_revenue"],  # type: ignore[arg-type]
            orders_by_state=dict(summary["orders_by_state"]),  # type: ignore[arg-type]
            top_products=top_products,
        )

    async def change_order_status(
        self,
        actor: AuthContext,
        order_id: int,
        new_state: OrderState,
    ) -> OrderRead:
        """Transition order state explicitly according to ``ALLOWED_ORDER_TRANSITIONS``."""
        AuthService.authorize(actor, Permission.MANAGE_ORDERS)
        order = await self._orders.get_by_id(order_id, for_update=True)
        if order is None:
            raise NotFoundError(f"Order {order_id} not found.")

        allowed = ALLOWED_ORDER_TRANSITIONS.get(order.state, frozenset())
        if new_state not in allowed:
            raise InvalidStateTransitionError(
                f"Cannot transition order #{order.id} from '{order.state.value}' "
                f"to '{new_state.value}'."
            )

        previous = order.state
        order.state = new_state
        saved = await self._orders.save(order)
        logger.info(
            "Order state changed",
            extra={
                "order_id": saved.id,
                "actor_telegram_id": actor.telegram_id,
                "previous_state": previous.value,
                "new_state": new_state.value,
            },
        )
        return OrderRead.model_validate(saved)
