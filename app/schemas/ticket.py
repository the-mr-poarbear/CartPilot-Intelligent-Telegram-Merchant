from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import OrderState, TicketStatus


class TicketCreate(BaseModel):
    """Customer escalation request."""

    reason: str = Field(min_length=3, max_length=2000)
    order_id: int | None = Field(default=None, gt=0)

    @field_validator("reason")
    @classmethod
    def _strip_reason(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 3:
            raise ValueError("Please briefly describe how we can help.")
        return cleaned


class TicketRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    assigned_admin_id: int | None
    order_id: int | None
    status: TicketStatus
    reason: str
    created_at: datetime
    updated_at: datetime


class TicketDetailRead(TicketRead):
    customer_telegram_id: int
    customer_username: str | None = None
    customer_firstname: str = ""
    customer_phone: str | None = None
    assigned_admin_telegram_id: int | None = None
    assigned_admin_username: str | None = None
    order_state: OrderState | None = None
    order_total_cost: Decimal | None = None
