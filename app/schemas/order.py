from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import OrderState


class OrderItemInput(BaseModel):
    """Customer-supplied line item (never contains price or product name)."""

    product_id: int = Field(gt=0)
    quantity: int = Field(gt=0, le=1000)


class OrderCreate(BaseModel):
    """Validated request to place an order."""

    items: list[OrderItemInput] = Field(min_length=1, max_length=50)
    address: str = Field(min_length=5, max_length=1000)
    phone_number: str = Field(min_length=5, max_length=32)
    idempotency_key: str | None = Field(default=None, max_length=128)

    @field_validator("address", "phone_number")
    @classmethod
    def _strip_required(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty.")
        return cleaned

    @field_validator("idempotency_key")
    @classmethod
    def _clean_idempotency(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class OrderItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    order_id: int
    product_id: int
    product_name: str
    price_per_item: Decimal
    quantity: int


class OrderRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    state: OrderState
    total_cost: Decimal
    address: str
    phone_number: str
    items: list[OrderItemRead] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class OrderStatusRead(BaseModel):
    order_id: int
    state: OrderState
    total_cost: Decimal
    updated_at: datetime


class SalesProductBreakdown(BaseModel):
    product_id: int
    product_name: str
    units_sold: int
    revenue: Decimal


class SalesReportRead(BaseModel):
    """SQL-computed sales metrics for a date range (never estimated by an LLM)."""

    date_from: datetime | None
    date_to: datetime | None
    total_orders: int
    revenue_orders: int
    total_revenue: Decimal
    orders_by_state: dict[str, int]
    top_products: list[SalesProductBreakdown] = Field(default_factory=list)
