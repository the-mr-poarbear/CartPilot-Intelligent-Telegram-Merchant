from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.enums import TicketStatus
from app.models.ticket import Ticket


class TicketRepository:
    """Async SQLAlchemy repository for human-support tickets."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def _with_relations():  # type: ignore[no-untyped-def]
        return (
            selectinload(Ticket.customer),
            selectinload(Ticket.assigned_admin),
            selectinload(Ticket.order),
        )

    async def get_by_id(self, ticket_id: int, *, for_update: bool = False) -> Ticket | None:
        stmt = select(Ticket).where(Ticket.id == ticket_id).options(*self._with_relations())
        if for_update:
            stmt = stmt.with_for_update()
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_tickets(
        self,
        *,
        status: TicketStatus | None = None,
        user_id: int | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> list[Ticket]:
        stmt = select(Ticket).options(*self._with_relations())
        if status is not None:
            stmt = stmt.where(Ticket.status == status)
        if user_id is not None:
            stmt = stmt.where(Ticket.user_id == user_id)
        stmt = stmt.order_by(Ticket.created_at.desc(), Ticket.id.desc()).limit(limit).offset(offset)
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def create(
        self,
        *,
        user_id: int,
        reason: str,
        order_id: int | None = None,
    ) -> Ticket:
        ticket = Ticket(
            user_id=user_id,
            order_id=order_id,
            status=TicketStatus.OPEN,
            reason=reason,
        )
        self._session.add(ticket)
        await self._session.flush()
        loaded = await self.get_by_id(ticket.id)
        assert loaded is not None
        return loaded

    async def save(self, ticket: Ticket) -> Ticket:
        await self._session.flush()
        self._session.expire(ticket, ["customer", "assigned_admin", "order"])
        loaded = await self.get_by_id(ticket.id)
        assert loaded is not None
        return loaded
