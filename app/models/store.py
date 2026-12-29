from sqlalchemy import CheckConstraint, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin


class StoreSettings(TimestampMixin, Base):
    """Singleton store configuration (payment card details and instructions)."""

    __tablename__ = "store_settings"
    __table_args__ = (CheckConstraint("id = 1", name="singleton_row"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    store_name: Mapped[str] = mapped_column(String(120), nullable=False, default="CartPilot")
    card_number: Mapped[str | None] = mapped_column(String(32), nullable=True)
    card_holder_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    bank_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    iban: Mapped[str | None] = mapped_column(String(40), nullable=True)
    payment_instructions: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
