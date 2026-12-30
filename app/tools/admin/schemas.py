from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.models.enums import CategoryArgDataType, OrderState, TicketStatus
from app.schemas.catalog import InventoryOperation, ProductSortBy


class AdminGetCategoriesInput(BaseModel):
    parent_category_id: int | None = Field(default=None, gt=0)
    include_subcategories: bool = Field(
        default=True,
        description=(
            "When true (default), return all nested descendant categories with full `path` "
            "strings. Set false to return direct children only."
        ),
    )


class AdminAddCategoryInput(BaseModel):
    category_name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=2000)
    parent_category_id: int | None = Field(default=None, gt=0)


class AdminUpdateCategoryInput(BaseModel):
    category_id: int = Field(gt=0)
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    parent_category_id: int | None = Field(default=None, gt=0)
    clear_parent: bool = False


class AdminAddCategoryAttributeInput(BaseModel):
    category_id: int = Field(gt=0)
    arg_name: str = Field(min_length=1, max_length=100)
    data_type: CategoryArgDataType = CategoryArgDataType.STRING
    is_required: bool = False
    is_filterable: bool = False
    allowed_values: list[Any] | None = None
    unit: str | None = Field(default=None, max_length=50)


class AdminUpdateCategoryAttributeInput(BaseModel):
    attribute_id: int = Field(gt=0)
    data_type: CategoryArgDataType | None = None
    unit: str | None = Field(default=None, max_length=50)
    clear_unit: bool = False
    allowed_values: list[Any] | None = None
    clear_allowed_values: bool = False
    is_required: bool | None = None
    is_filterable: bool | None = None


class AdminCreateProductInput(BaseModel):
    category_id: int = Field(gt=0)
    product_name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=5000)
    price: Decimal = Field(ge=0)
    inventory: int = Field(ge=0, default=0)
    attributes: dict[str, Any] = Field(default_factory=dict)


class AdminUpdateProductInput(BaseModel):
    product_id: int = Field(gt=0)
    category_id: int | None = Field(default=None, gt=0)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    price: Decimal | None = Field(default=None, ge=0)
    is_active: bool | None = None
    attributes: dict[str, Any] | None = None


class AdminProductIdInput(BaseModel):
    product_id: int = Field(gt=0)


class AdminUpdateInventoryInput(BaseModel):
    product_id: int = Field(gt=0)
    quantity: int = Field(ge=0)
    operation: InventoryOperation


class AdminFindProductsInput(BaseModel):
    category_id: int | None = Field(default=None, gt=0)
    min_price: Decimal | None = Field(default=None, ge=0)
    max_price: Decimal | None = Field(default=None, ge=0)
    keyword: str | None = Field(default=None, max_length=200)
    attributes: dict[str, Any] = Field(default_factory=dict)
    in_stock_only: bool = False
    include_inactive: bool = False
    sort_by: ProductSortBy = Field(
        default=ProductSortBy.NEWEST,
        description=(
            "Sort order for results: 'price_asc' (cheapest/most affordable first), "
            "'price_desc' (most expensive first), 'name_asc' (alphabetical), or "
            "'newest' (most recently added, default)."
        ),
    )
    limit: int = Field(default=10, ge=1, le=50)
    offset: int = Field(default=0, ge=0)


class AdminGetOrdersInput(BaseModel):
    state: OrderState | None = Field(default=None, description="Optional order state filter.")
    user_id: int | None = Field(default=None, gt=0, description="Optional internal customer ID.")
    limit: int = Field(default=10, ge=1, le=50)
    offset: int = Field(default=0, ge=0)


class AdminOrderIdInput(BaseModel):
    order_id: int = Field(gt=0)


class AdminChangeOrderStatusInput(BaseModel):
    order_id: int = Field(gt=0)
    new_status: OrderState


class AdminListCustomersInput(BaseModel):
    limit: int = Field(default=10, ge=1, le=50)
    offset: int = Field(default=0, ge=0)


class AdminCustomerIdInput(BaseModel):
    user_id: int = Field(gt=0)


class AdminPendingPaymentsInput(BaseModel):
    limit: int = Field(default=10, ge=1, le=50)
    offset: int = Field(default=0, ge=0)


class AdminPaymentIdInput(BaseModel):
    payment_id: int = Field(gt=0)


class AdminSalesReportInput(BaseModel):
    date_from: datetime | None = Field(
        default=None,
        description="Optional ISO-8601 start timestamp (inclusive).",
    )
    date_to: datetime | None = Field(
        default=None,
        description="Optional ISO-8601 end timestamp (inclusive).",
    )


class AdminBulkAddCategoriesInput(BaseModel):
    items: list[AdminAddCategoryInput] = Field(min_length=1, max_length=100)


class AdminBulkAddAttributesInput(BaseModel):
    items: list[AdminAddCategoryAttributeInput] = Field(min_length=1, max_length=100)


class AdminBulkCreateProductsInput(BaseModel):
    items: list[AdminCreateProductInput] = Field(min_length=1, max_length=100)


class AdminExportCsvInput(BaseModel):
    table: Literal["categories", "attrs", "products"] = Field(
        description="Which catalog table to export as a downloadable CSV file."
    )


class AdminRequestCsvImportInput(BaseModel):
    table: Literal["categories", "attrs", "products", "choose"] = Field(
        default="choose",
        description=(
            "Target table for CSV import ('categories', 'attrs', 'products'), or 'choose' to "
            "show all three buttons."
        ),
    )


class AdminGetTicketsInput(BaseModel):
    status: TicketStatus | None = Field(default=None)
    limit: int = Field(default=10, ge=1, le=50)
    offset: int = Field(default=0, ge=0)


class AdminTicketIdInput(BaseModel):
    ticket_id: int = Field(gt=0)


class AdminSetCardInput(BaseModel):
    card_number: str = Field(
        min_length=8,
        max_length=32,
        description="Store bank card number shown to customers for transfers.",
    )
    card_holder_name: str = Field(
        min_length=2,
        max_length=120,
        description="Full name of the bank card holder.",
    )
    bank_name: str | None = Field(default=None, max_length=120)
    iban: str | None = Field(default=None, max_length=40, description="Optional IBAN / Shaba.")
    payment_instructions: str | None = Field(
        default=None,
        max_length=2000,
        description="Optional transfer note shown below the card details.",
    )
    store_name: str | None = Field(default=None, min_length=1, max_length=120)
