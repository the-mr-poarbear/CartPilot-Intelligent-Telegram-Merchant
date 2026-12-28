from typing import TYPE_CHECKING

from sqlalchemy import Enum, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, BigIntPK, TimestampMixin
from app.models.enums import TicketStatus

if TYPE_CHECKING:
    from app.models.order import Order
    from app.models.user import User


class Ticket(TimestampMixin, Base):
    """Request for human support assistance."""

    __tablename__ = "tickets"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        BigIntPK,
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    assigned_admin_id: Mapped[int | None] = mapped_column(
        BigIntPK,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    order_id: Mapped[int | None] = mapped_column(
        BigIntPK,
        ForeignKey("orders.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    status: Mapped[TicketStatus] = mapped_column(
        Enum(
            TicketStatus,
            name="ticket_status",
            native_enum=False,
            create_constraint=True,
            validate_strings=True,
            length=32,
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
        default=TicketStatus.OPEN,
        index=True,
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)

    customer: Mapped["User"] = relationship(
        back_populates="tickets",
        foreign_keys=[user_id],
    )
    assigned_admin: Mapped["User | None"] = relationship(
        back_populates="assigned_tickets",
        foreign_keys=[assigned_admin_id],
    )
    order: Mapped["Order | None"] = relationship(back_populates="tickets")

