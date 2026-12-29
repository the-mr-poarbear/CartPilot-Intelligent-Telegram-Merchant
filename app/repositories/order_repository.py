from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.enums import OrderState
from app.models.order import Order, OrderItem

_REVENUE_STATES: tuple[OrderState, ...] = (
    OrderState.CONFIRMED,
    OrderState.PROCESSING,
    OrderState.SHIPPED,
    OrderState.DELIVERED,
)


class OrderRepository:
    """Async SQLAlchemy repository for orders and immutable order line items."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, order_id: int, *, for_update: bool = False) -> Order | None:
        stmt = select(Order).where(Order.id == order_id).options(selectinload(Order.items))
        if for_update:
            stmt = stmt.with_for_update()
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_idempotency_key(self, idempotency_key: str) -> Order | None:
        stmt = (
            select(Order)
            .where(Order.idempotency_key == idempotency_key)
            .options(selectinload(Order.items))
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_by_user(
        self,
        user_id: int,
        *,
        limit: int = 20,
        offset: int = 0,
    ) -> list[Order]:
        stmt = (
            select(Order)
            .where(Order.user_id == user_id)
            .options(selectinload(Order.items))
            .order_by(Order.created_at.desc(), Order.id.desc())
            .limit(limit)
            .offset(offset)
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def list_orders(
        self,
        *,
        state: OrderState | None = None,
        user_id: int | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> list[Order]:
        stmt = select(Order).options(selectinload(Order.items))
        if state is not None:
            stmt = stmt.where(Order.state == state)
        if user_id is not None:
            stmt = stmt.where(Order.user_id == user_id)
        stmt = stmt.order_by(Order.created_at.desc(), Order.id.desc()).limit(limit).offset(offset)
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def get_sales_summary(
        self,
        *,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        top_limit: int = 5,
    ) -> dict[str, object]:
        """Compute deterministic sales aggregates directly in SQL."""
        filters = []
        if date_from is not None:
            filters.append(Order.created_at >= date_from)
        if date_to is not None:
            filters.append(Order.created_at <= date_to)

        # Orders grouped by state
        state_stmt = select(Order.state, func.count(Order.id)).where(*filters).group_by(Order.state)
        state_rows = (await self._session.execute(state_stmt)).all()
        orders_by_state = {state.value: int(count) for state, count in state_rows}
        total_orders = sum(orders_by_state.values())

        # Revenue only from confirmed+ orders (never pending/awaiting/cancelled)
        rev_stmt = select(
            func.count(Order.id),
            func.coalesce(func.sum(Order.total_cost), Decimal("0.00")),
        ).where(*filters, Order.state.in_(_REVENUE_STATES))
        revenue_orders, total_revenue = (await self._session.execute(rev_stmt)).one()

        # Top products by units sold & revenue within confirmed+ orders
        top_stmt = (
            select(
                OrderItem.product_id,
                OrderItem.product_name,
                func.coalesce(func.sum(OrderItem.quantity), 0).label("units_sold"),
                func.coalesce(
                    func.sum(OrderItem.price_per_item * OrderItem.quantity),
                    Decimal("0.00"),
                ).label("revenue"),
            )
            .join(Order, Order.id == OrderItem.order_id)
            .where(*filters, Order.state.in_(_REVENUE_STATES))
            .group_by(OrderItem.product_id, OrderItem.product_name)
            .order_by(func.sum(OrderItem.quantity).desc())
            .limit(top_limit)
        )
        top_rows = (await self._session.execute(top_stmt)).all()
        top_products = [
            {
                "product_id": pid,
                "product_name": pname,
                "units_sold": int(units),
                "revenue": Decimal(str(rev)),
            }
            for pid, pname, units, rev in top_rows
        ]

        return {
            "total_orders": total_orders,
            "revenue_orders": int(revenue_orders),
            "total_revenue": Decimal(str(total_revenue)),
            "orders_by_state": orders_by_state,
            "top_products": top_products,
        }

    async def create(
        self,
        *,
        user_id: int,
        state: OrderState,
        total_cost: Decimal,
        address: str,
        phone_number: str,
        idempotency_key: str | None,
        items: list[tuple[int, str, Decimal, int]],
    ) -> Order:
        order = Order(
            user_id=user_id,
            state=state,
            total_cost=total_cost,
            address=address,
            phone_number=phone_number,
            idempotency_key=idempotency_key,
        )
        self._session.add(order)
        await self._session.flush()

        for product_id, product_name, price_per_item, quantity in items:
            self._session.add(
                OrderItem(
                    order_id=order.id,
                    product_id=product_id,
                    product_name=product_name,
                    price_per_item=price_per_item,
                    quantity=quantity,
                )
            )
        await self._session.flush()

        loaded = await self.get_by_id(order.id)
        assert loaded is not None
        return loaded

    async def save(self, order: Order) -> Order:
        await self._session.flush()
        loaded = await self.get_by_id(order.id)
        assert loaded is not None
        return loaded
