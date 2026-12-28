from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, BigIntPK, TimestampMixin
from app.models.enums import CategoryArgDataType


class Category(TimestampMixin, Base):
    """Hierarchical product category."""

    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    parent_id: Mapped[int | None] = mapped_column(
        BigIntPK,
        ForeignKey("categories.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")

    parent: Mapped["Category | None"] = relationship(
        remote_side=[id],
        back_populates="children",
    )
    children: Mapped[list["Category"]] = relationship(back_populates="parent")
    attribute_keys: Mapped[list["CategoryArgsKeys"]] = relationship(
        back_populates="category",
        cascade="all, delete-orphan",
    )
    products: Mapped[list["Product"]] = relationship(back_populates="category")


class CategoryArgsKeys(TimestampMixin, Base):
    """Dynamic attribute definitions belonging to a category."""

    __tablename__ = "category_args_keys"
    __table_args__ = (UniqueConstraint("category_id", "arg_name", name="uq_category_arg_name"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    category_id: Mapped[int] = mapped_column(
        BigIntPK,
        ForeignKey("categories.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    arg_name: Mapped[str] = mapped_column(String(100), nullable=False)
    unit: Mapped[str | None] = mapped_column(String(50), nullable=True)
    allowed_values: Mapped[list[Any] | None] = mapped_column(JSON, nullable=True)
    is_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    data_type: Mapped[CategoryArgDataType] = mapped_column(
        Enum(
            CategoryArgDataType,
            name="category_arg_data_type",
            native_enum=False,
            create_constraint=True,
            validate_strings=True,
            length=32,
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
        default=CategoryArgDataType.STRING,
    )
    is_filterable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    category: Mapped["Category"] = relationship(back_populates="attribute_keys")
    values: Mapped[list["ProductsArgs"]] = relationship(back_populates="attribute_key")


class Product(TimestampMixin, Base):
    """Catalog product belonging to a category."""

    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("inventory >= 0", name="non_negative_inventory"),
        CheckConstraint("price >= 0", name="non_negative_price"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    category_id: Mapped[int] = mapped_column(
        BigIntPK,
        ForeignKey("categories.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    price: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    inventory: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)

    category: Mapped["Category"] = relationship(back_populates="products")
    attributes: Mapped[list["ProductsArgs"]] = relationship(
        back_populates="product",
        cascade="all, delete-orphan",
    )
    media_items: Mapped[list["ProductMedia"]] = relationship(
        back_populates="product",
        cascade="all, delete-orphan",
    )


class ProductsArgs(Base):
    """Category-specific attribute values for a product."""

    __tablename__ = "products_args"
    __table_args__ = (UniqueConstraint("product_id", "arg_id", name="uq_product_arg"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(
        BigIntPK,
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    arg_id: Mapped[int] = mapped_column(
        BigIntPK,
        ForeignKey("category_args_keys.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    arg_value: Mapped[str] = mapped_column(Text, nullable=False)

    product: Mapped["Product"] = relationship(back_populates="attributes")
    attribute_key: Mapped["CategoryArgsKeys"] = relationship(back_populates="values")


class ProductMedia(Base):
    """Telegram file IDs or storage references for product media."""

    __tablename__ = "product_media"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(
        BigIntPK,
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    media: Mapped[str] = mapped_column(String(512), nullable=False)
    media_type: Mapped[str] = mapped_column(String(32), nullable=False, default="photo")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    product: Mapped["Product"] = relationship(back_populates="media_items")

