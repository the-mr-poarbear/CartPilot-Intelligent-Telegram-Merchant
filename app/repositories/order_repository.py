from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.enums import OrderState
from app.models.order import Order, OrderItem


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

    async def list_by_user(self, user_id: int, *, limit: int = 20) -> list[Order]:
        stmt = (
            select(Order)
            .where(Order.user_id == user_id)
            .options(selectinload(Order.items))
            .order_by(Order.created_at.desc(), Order.id.desc())
            .limit(limit)
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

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
