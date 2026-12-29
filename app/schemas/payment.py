from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import OrderState, PaymentStatus


class PaymentAttachmentType(StrEnum):
    """Supported payment receipt attachment types."""

    PHOTO = "photo"
    DOCUMENT = "document"
    TEXT = "text"


class PaymentSubmitInput(BaseModel):
    """Customer-submitted payment proof (amount is always derived from DB order total)."""

    order_id: int = Field(gt=0)
    attachment: str = Field(min_length=1, max_length=4000)
    attachment_type: PaymentAttachmentType = PaymentAttachmentType.TEXT

    @field_validator("attachment")
    @classmethod
    def _strip_attachment(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Payment proof cannot be empty.")
        return cleaned


class PaymentAttachmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    payment_id: int
    attachment: str
    attachment_type: str
    created_at: datetime


class PaymentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    order_id: int
    amount: Decimal
    status: PaymentStatus
    verified_by: int | None
    verified_at: datetime | None
    rejection_reason: str | None
    attachments: list[PaymentAttachmentRead] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class PaymentDecisionResult(BaseModel):
    payment: PaymentRead
    order_state: OrderState
    customer_telegram_id: int | None = None
