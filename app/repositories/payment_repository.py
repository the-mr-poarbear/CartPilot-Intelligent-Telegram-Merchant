from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.enums import PaymentStatus
from app.models.order import Order
from app.models.payment import Payment, PaymentAttachment


class PaymentRepository:
    """Async SQLAlchemy repository for payment attempts and receipt attachments."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, payment_id: int, *, for_update: bool = False) -> Payment | None:
        stmt = (
            select(Payment)
            .where(Payment.id == payment_id)
            .options(
                selectinload(Payment.attachments),
                selectinload(Payment.order).selectinload(Order.user),
            )
        )
        if for_update:
            stmt = stmt.with_for_update()
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_pending(self, *, limit: int = 20, offset: int = 0) -> list[Payment]:
        stmt = (
            select(Payment)
            .where(Payment.status == PaymentStatus.PENDING)
            .options(
                selectinload(Payment.attachments),
                selectinload(Payment.order).selectinload(Order.user),
            )
            .order_by(Payment.created_at.asc(), Payment.id.asc())
            .limit(limit)
            .offset(offset)
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def list_by_order(self, order_id: int) -> list[Payment]:
        stmt = (
            select(Payment)
            .where(Payment.order_id == order_id)
            .options(selectinload(Payment.attachments))
            .order_by(Payment.created_at.desc(), Payment.id.desc())
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def create(
        self,
        *,
        order_id: int,
        amount: Decimal,
        attachment: str,
        attachment_type: str,
    ) -> Payment:
        payment = Payment(
            order_id=order_id,
            amount=amount,
            status=PaymentStatus.PENDING,
        )
        self._session.add(payment)
        await self._session.flush()

        self._session.add(
            PaymentAttachment(
                payment_id=payment.id,
                attachment=attachment,
                attachment_type=attachment_type,
            )
        )
        await self._session.flush()

        loaded = await self.get_by_id(payment.id)
        assert loaded is not None
        return loaded

    async def save(self, payment: Payment) -> Payment:
        await self._session.flush()
        loaded = await self.get_by_id(payment.id)
        assert loaded is not None
        return loaded
