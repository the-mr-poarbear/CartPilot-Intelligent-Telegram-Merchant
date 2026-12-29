from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field

from app.schemas.catalog import ProductSortBy
from app.schemas.order import OrderItemInput


class GetCategoriesInput(BaseModel):
    parent_category_id: int | None = Field(
        default=None,
        gt=0,
        description="Optional parent category ID. Omit to list top-level categories.",
    )


class GetCategoryAttributesInput(BaseModel):
    category_id: int = Field(gt=0, description="Numeric ID of the category.")


class FindProductsInput(BaseModel):
    category_id: int | None = Field(default=None, gt=0, description="Filter by category ID.")
    min_price: Decimal | None = Field(default=None, ge=0, description="Minimum unit price.")
    max_price: Decimal | None = Field(default=None, ge=0, description="Maximum unit price.")
    keyword: str | None = Field(
        default=None,
        max_length=200,
        description="Optional keyword matched against product name and description.",
    )
    attributes: dict[str, Any] = Field(
        default_factory=dict,
        description="Filterable dynamic attributes as key-value pairs.",
    )
    in_stock_only: bool = Field(
        default=False,
        description="When true, return only products with inventory > 0.",
    )
    sort_by: ProductSortBy = Field(default=ProductSortBy.NEWEST)
    limit: int = Field(default=10, ge=1, le=20)


class GetProductInput(BaseModel):
    product_id: int = Field(gt=0, description="Numeric product ID.")


class UpdateCustomerProfileInput(BaseModel):
    firstname: str | None = Field(default=None, max_length=128)
    lastname: str | None = Field(default=None, max_length=128)
    phone_number: str | None = Field(default=None, max_length=32)


class PlaceOrderInput(BaseModel):
    items: list[OrderItemInput] = Field(
        min_length=1,
        max_length=50,
        description="List of products with product_id and quantity only. Never pass prices.",
    )
    address: str = Field(min_length=5, max_length=1000, description="Full delivery address.")
    phone_number: str = Field(min_length=5, max_length=32, description="Contact phone number.")
    idempotency_key: str | None = Field(
        default=None,
        max_length=128,
        description="Optional unique key to prevent duplicate order submission.",
    )


class GetOrderInput(BaseModel):
    order_id: int = Field(gt=0, description="Numeric order ID.")
