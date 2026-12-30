from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field

from app.schemas.catalog import ProductSortBy
from app.schemas.order import OrderItemInput
from app.schemas.payment import PaymentAttachmentType


class GetCategoriesInput(BaseModel):
    parent_category_id: int | None = Field(
        default=None,
        gt=0,
        description="Optional parent category ID. Omit to browse from the root.",
    )
    include_subcategories: bool = Field(
        default=True,
        description=(
            "When true (default), return all nested descendant categories with full `path` "
            "strings. Set false to return direct children only."
        ),
    )


class GetCategoryAttributesInput(BaseModel):
    category_id: int = Field(gt=0, description="Numeric ID of the category.")


class GetAttributeValuesInput(BaseModel):
    arg_name: str = Field(
        min_length=1,
        max_length=100,
        description="Attribute identifier (e.g. 'brand', 'color', 'ram_gb').",
    )
    category_id: int | None = Field(
        default=None,
        gt=0,
        description="Optional category ID to scope distinct values to that category tree.",
    )
    include_subcategories: bool = Field(default=True)
    in_stock_only: bool = Field(
        default=True,
        description="When true, return values present on currently in-stock active products.",
    )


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
    sort_by: ProductSortBy = Field(
        default=ProductSortBy.NEWEST,
        description=(
            "Sort order for results: 'price_asc' (cheapest/most affordable first), "
            "'price_desc' (most expensive first), 'name_asc' (alphabetical), or "
            "'newest' (most recently added, default)."
        ),
    )
    limit: int = Field(default=10, ge=1, le=50)
    offset: int = Field(default=0, ge=0, description="Number of matching products to skip.")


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


class ListMyOrdersInput(BaseModel):
    limit: int = Field(
        default=10,
        ge=1,
        le=50,
        description="Maximum number of recent orders to return for the authenticated customer.",
    )
    offset: int = Field(
        default=0,
        ge=0,
        description="Number of orders to skip for pagination.",
    )


class SubmitPaymentProofInput(BaseModel):
    order_id: int = Field(gt=0, description="Numeric ID of the order awaiting payment.")
    attachment: str | None = Field(
        default=None,
        min_length=1,
        max_length=4000,
        description=(
            "Payment proof text or Telegram file ID. Leave empty when "
            "use_verbatim_message=true."
        ),
    )
    attachment_type: PaymentAttachmentType = Field(
        default=PaymentAttachmentType.TEXT,
        description="Type of payment proof: 'text', 'photo', or 'document'.",
    )
    use_verbatim_message: bool = Field(
        default=False,
        description=(
            "When true, the backend saves the customer's exact incoming message text "
            "unmodified (strongly preferred for bank receipts and transfer SMS messages)."
        ),
    )


class EmptyInput(BaseModel):
    """Empty parameter schema for context-free read tools."""


class AskHumanInput(BaseModel):
    reason: str = Field(
        min_length=3,
        max_length=2000,
        description=(
            "Brief summary of the customer's issue requiring human assistance, written in the "
            "configured store language."
        ),
    )
    order_id: int | None = Field(
        default=None,
        gt=0,
        description="Optional order ID related to the issue (must belong to this customer).",
    )
