from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import CategoryArgDataType


class InventoryOperation(StrEnum):
    """Explicit inventory adjustment operations."""

    SET = "set"
    INCREASE = "increase"
    DECREASE = "decrease"


class ProductSortBy(StrEnum):
    """Supported deterministic product search sort orders."""

    NEWEST = "newest"
    PRICE_ASC = "price_asc"
    PRICE_DESC = "price_desc"
    NAME_ASC = "name_asc"


# --- Category & Attribute Definitions ---


class CategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=2000)
    parent_id: int | None = Field(default=None, gt=0)

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Category name cannot be empty.")
        return cleaned


class CategoryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    parent_id: int | None = Field(default=None, gt=0)
    clear_parent: bool = False

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Category name cannot be empty.")
        return cleaned


class CategoryArgCreate(BaseModel):
    category_id: int = Field(gt=0)
    arg_name: str = Field(min_length=1, max_length=100)
    data_type: CategoryArgDataType = CategoryArgDataType.STRING
    unit: str | None = Field(default=None, max_length=50)
    allowed_values: list[Any] | None = None
    is_required: bool = False
    is_filterable: bool = False

    @field_validator("arg_name")
    @classmethod
    def _normalize_arg_name(cls, value: str) -> str:
        cleaned = value.strip().lower().replace(" ", "_")
        if not cleaned:
            raise ValueError("Attribute name cannot be empty.")
        return cleaned

    @field_validator("unit")
    @classmethod
    def _clean_unit(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class CategoryArgUpdate(BaseModel):
    unit: str | None = Field(default=None, max_length=50)
    clear_unit: bool = False
    allowed_values: list[Any] | None = None
    clear_allowed_values: bool = False
    is_required: bool | None = None
    is_filterable: bool | None = None
    data_type: CategoryArgDataType | None = None


class CategoryArgRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    category_id: int
    arg_name: str
    unit: str | None
    allowed_values: list[Any] | None
    is_required: bool
    data_type: CategoryArgDataType
    is_filterable: bool
    created_at: datetime
    updated_at: datetime


class CategoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    parent_id: int | None
    name: str
    description: str
    created_at: datetime
    updated_at: datetime


class CategoryDetailRead(CategoryRead):
    attributes: list[CategoryArgRead] = Field(default_factory=list)


# --- Product & Media ---


class ProductCreate(BaseModel):
    category_id: int = Field(gt=0)
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=5000)
    price: Decimal = Field(ge=0)
    inventory: int = Field(ge=0, default=0)
    attributes: dict[str, Any] = Field(default_factory=dict)

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Product name cannot be empty.")
        return cleaned


class ProductUpdate(BaseModel):
    category_id: int | None = Field(default=None, gt=0)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    price: Decimal | None = Field(default=None, ge=0)
    is_active: bool | None = None
    attributes: dict[str, Any] | None = None

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Product name cannot be empty.")
        return cleaned


class InventoryUpdate(BaseModel):
    quantity: int = Field(ge=0)
    operation: InventoryOperation


class ProductMediaCreate(BaseModel):
    media: str = Field(min_length=1, max_length=512)
    media_type: str = Field(default="photo", min_length=1, max_length=32)

    @field_validator("media")
    @classmethod
    def _strip_media(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Media reference cannot be empty.")
        return cleaned


class ProductMediaRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    product_id: int
    media: str
    media_type: str
    created_at: datetime


class ProductAttributeValueRead(BaseModel):
    arg_id: int
    arg_name: str
    arg_value: str
    data_type: CategoryArgDataType
    unit: str | None = None


class ProductRead(BaseModel):
    id: int
    category_id: int
    category_name: str
    name: str
    description: str
    price: Decimal
    inventory: int
    is_active: bool
    attributes: list[ProductAttributeValueRead] = Field(default_factory=list)
    media_items: list[ProductMediaRead] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


# --- Search ---


class ProductSearchFilters(BaseModel):
    category_id: int | None = Field(default=None, gt=0)
    include_subcategories: bool = True
    min_price: Decimal | None = Field(default=None, ge=0)
    max_price: Decimal | None = Field(default=None, ge=0)
    keyword: str | None = Field(default=None, max_length=200)
    attributes: dict[str, Any] = Field(default_factory=dict)
    in_stock_only: bool = False
    include_inactive: bool = False
    sort_by: ProductSortBy = ProductSortBy.NEWEST
    limit: int = Field(default=20, ge=1, le=50)
    offset: int = Field(default=0, ge=0)

    @field_validator("keyword")
    @classmethod
    def _clean_keyword(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None
