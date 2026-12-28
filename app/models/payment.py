from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, Enum, ForeignKey, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, BigIntPK, TimestampMixin
from app.models.enums import PaymentStatus

if TYPE_CHECKING:
    from app.models.order import Order
    from app.models.user import User


class Payment(TimestampMixin, Base):
    """Payment attempt for an order, verified explicitly by an administrator."""

    __tablename__ = "payments"
    __table_args__ = (CheckConstraint("amount >= 0", name="non_negative_amount"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(
        BigIntPK,
        ForeignKey("orders.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    status: Mapped[PaymentStatus] = mapped_column(
        Enum(
            PaymentStatus,
            name="payment_status",
            native_enum=False,
            create_constraint=True,
            validate_strings=True,
            length=32,
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
        default=PaymentStatus.PENDING,
        index=True,
    )
    verified_by: Mapped[int | None] = mapped_column(
        BigIntPK,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    order: Mapped["Order"] = relationship(back_populates="payments")
    verifier: Mapped["User | None"] = relationship(
        back_populates="verified_payments",
        foreign_keys=[verified_by],
    )
    attachments: Mapped[list["PaymentAttachment"]] = relationship(
        back_populates="payment",
        cascade="all, delete-orphan",
    )


class PaymentAttachment(Base):
    """Receipt attachment reference linked to a payment attempt."""

    __tablename__ = "payment_attachments"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    payment_id: Mapped[int] = mapped_column(
        BigIntPK,
        ForeignKey("payments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    attachment: Mapped[str] = mapped_column(String(512), nullable=False)
    attachment_type: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    payment: Mapped["Payment"] = relationship(back_populates="attachments")

