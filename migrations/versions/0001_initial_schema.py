"""Initial CartPilot database schema.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001_initial_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_BIGINT_PK = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def upgrade() -> None:
    # 1. users
    op.create_table(
        "users",
        sa.Column("id", _BIGINT_PK, autoincrement=True, nullable=False),
        sa.Column("telegram_id", sa.BigInteger(), nullable=False),
        sa.Column("username", sa.String(length=64), nullable=True),
        sa.Column("firstname", sa.String(length=128), nullable=False),
        sa.Column("lastname", sa.String(length=128), nullable=True),
        sa.Column("phone_number", sa.String(length=32), nullable=True),
        sa.Column(
            "role",
            sa.Enum(
                "customer",
                "support",
                "admin",
                "owner",
                name="user_role",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
    )
    op.create_index(op.f("ix_users_telegram_id"), "users", ["telegram_id"], unique=True)
    op.create_index(op.f("ix_users_role"), "users", ["role"], unique=False)

    # 2. categories
    op.create_table(
        "categories",
        sa.Column("id", _BIGINT_PK, autoincrement=True, nullable=False),
        sa.Column("parent_id", _BIGINT_PK, nullable=True),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["parent_id"],
            ["categories.id"],
            name=op.f("fk_categories_parent_id_categories"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_categories")),
    )
    op.create_index(op.f("ix_categories_parent_id"), "categories", ["parent_id"], unique=False)
    op.create_index(op.f("ix_categories_name"), "categories", ["name"], unique=False)

    # 3. category_args_keys
    op.create_table(
        "category_args_keys",
        sa.Column("id", _BIGINT_PK, autoincrement=True, nullable=False),
        sa.Column("category_id", _BIGINT_PK, nullable=False),
        sa.Column("arg_name", sa.String(length=100), nullable=False),
        sa.Column("unit", sa.String(length=50), nullable=True),
        sa.Column("allowed_values", sa.JSON(), nullable=True),
        sa.Column("is_required", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "data_type",
            sa.Enum(
                "string",
                "integer",
                "decimal",
                "boolean",
                name="category_arg_data_type",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("is_filterable", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["categories.id"],
            name=op.f("fk_category_args_keys_category_id_categories"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_category_args_keys")),
        sa.UniqueConstraint("category_id", "arg_name", name="uq_category_arg_name"),
    )
    op.create_index(
        op.f("ix_category_args_keys_category_id"),
        "category_args_keys",
        ["category_id"],
        unique=False,
    )

    # 4. products
    op.create_table(
        "products",
        sa.Column("id", _BIGINT_PK, autoincrement=True, nullable=False),
        sa.Column("category_id", _BIGINT_PK, nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("price", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("inventory", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("inventory >= 0", name=op.f("ck_products_non_negative_inventory")),
        sa.CheckConstraint("price >= 0", name=op.f("ck_products_non_negative_price")),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["categories.id"],
            name=op.f("fk_products_category_id_categories"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_products")),
    )
    op.create_index(op.f("ix_products_category_id"), "products", ["category_id"], unique=False)
    op.create_index(op.f("ix_products_name"), "products", ["name"], unique=False)
    op.create_index(op.f("ix_products_is_active"), "products", ["is_active"], unique=False)

    # 5. products_args
    op.create_table(
        "products_args",
        sa.Column("id", _BIGINT_PK, autoincrement=True, nullable=False),
        sa.Column("product_id", _BIGINT_PK, nullable=False),
        sa.Column("arg_id", _BIGINT_PK, nullable=False),
        sa.Column("arg_value", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["arg_id"],
            ["category_args_keys.id"],
            name=op.f("fk_products_args_arg_id_category_args_keys"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            name=op.f("fk_products_args_product_id_products"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_products_args")),
        sa.UniqueConstraint("product_id", "arg_id", name="uq_product_arg"),
    )
    op.create_index(
        op.f("ix_products_args_product_id"), "products_args", ["product_id"], unique=False
    )
    op.create_index(op.f("ix_products_args_arg_id"), "products_args", ["arg_id"], unique=False)

    # 6. product_media
    op.create_table(
        "product_media",
        sa.Column("id", _BIGINT_PK, autoincrement=True, nullable=False),
        sa.Column("product_id", _BIGINT_PK, nullable=False),
        sa.Column("media", sa.String(length=512), nullable=False),
        sa.Column("media_type", sa.String(length=32), nullable=False, server_default="photo"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            name=op.f("fk_product_media_product_id_products"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_product_media")),
    )
    op.create_index(
        op.f("ix_product_media_product_id"), "product_media", ["product_id"], unique=False
    )

    # 7. orders
    op.create_table(
        "orders",
        sa.Column("id", _BIGINT_PK, autoincrement=True, nullable=False),
        sa.Column("user_id", _BIGINT_PK, nullable=False),
        sa.Column(
            "state",
            sa.Enum(
                "pending",
                "awaiting_payment",
                "payment_submitted",
                "confirmed",
                "processing",
                "shipped",
                "delivered",
                "cancelled",
                name="order_state",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("total_cost", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("address", sa.Text(), nullable=False),
        sa.Column("phone_number", sa.String(length=32), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("total_cost >= 0", name=op.f("ck_orders_non_negative_total_cost")),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_orders_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_orders")),
        sa.UniqueConstraint("idempotency_key", name=op.f("uq_orders_idempotency_key")),
    )
    op.create_index(op.f("ix_orders_user_id"), "orders", ["user_id"], unique=False)
    op.create_index(op.f("ix_orders_state"), "orders", ["state"], unique=False)

    # 8. order_items
    op.create_table(
        "order_items",
        sa.Column("id", _BIGINT_PK, autoincrement=True, nullable=False),
        sa.Column("order_id", _BIGINT_PK, nullable=False),
        sa.Column("product_id", _BIGINT_PK, nullable=False),
        sa.Column("product_name", sa.String(length=200), nullable=False),
        sa.Column("price_per_item", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "price_per_item >= 0",
            name=op.f("ck_order_items_non_negative_price_per_item"),
        ),
        sa.CheckConstraint("quantity > 0", name=op.f("ck_order_items_positive_quantity")),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["orders.id"],
            name=op.f("fk_order_items_order_id_orders"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            name=op.f("fk_order_items_product_id_products"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_order_items")),
    )
    op.create_index(op.f("ix_order_items_order_id"), "order_items", ["order_id"], unique=False)
    op.create_index(op.f("ix_order_items_product_id"), "order_items", ["product_id"], unique=False)

    # 9. payments
    op.create_table(
        "payments",
        sa.Column("id", _BIGINT_PK, autoincrement=True, nullable=False),
        sa.Column("order_id", _BIGINT_PK, nullable=False),
        sa.Column("amount", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "pending",
                "approved",
                "rejected",
                name="payment_status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("verified_by", _BIGINT_PK, nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("amount >= 0", name=op.f("ck_payments_non_negative_amount")),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["orders.id"],
            name=op.f("fk_payments_order_id_orders"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["verified_by"],
            ["users.id"],
            name=op.f("fk_payments_verified_by_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payments")),
    )
    op.create_index(op.f("ix_payments_order_id"), "payments", ["order_id"], unique=False)
    op.create_index(op.f("ix_payments_status"), "payments", ["status"], unique=False)
    op.create_index(op.f("ix_payments_verified_by"), "payments", ["verified_by"], unique=False)

    # 10. payment_attachments
    op.create_table(
        "payment_attachments",
        sa.Column("id", _BIGINT_PK, autoincrement=True, nullable=False),
        sa.Column("payment_id", _BIGINT_PK, nullable=False),
        sa.Column("attachment", sa.String(length=512), nullable=False),
        sa.Column("attachment_type", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["payment_id"],
            ["payments.id"],
            name=op.f("fk_payment_attachments_payment_id_payments"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payment_attachments")),
    )
    op.create_index(
        op.f("ix_payment_attachments_payment_id"),
        "payment_attachments",
        ["payment_id"],
        unique=False,
    )

    # 11. tickets
    op.create_table(
        "tickets",
        sa.Column("id", _BIGINT_PK, autoincrement=True, nullable=False),
        sa.Column("user_id", _BIGINT_PK, nullable=False),
        sa.Column("assigned_admin_id", _BIGINT_PK, nullable=True),
        sa.Column("order_id", _BIGINT_PK, nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "open",
                "assigned",
                "resolved",
                name="ticket_status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["assigned_admin_id"],
            ["users.id"],
            name=op.f("fk_tickets_assigned_admin_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["orders.id"],
            name=op.f("fk_tickets_order_id_orders"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_tickets_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tickets")),
    )
    op.create_index(op.f("ix_tickets_user_id"), "tickets", ["user_id"], unique=False)
    op.create_index(
        op.f("ix_tickets_assigned_admin_id"),
        "tickets",
        ["assigned_admin_id"],
        unique=False,
    )
    op.create_index(op.f("ix_tickets_order_id"), "tickets", ["order_id"], unique=False)
    op.create_index(op.f("ix_tickets_status"), "tickets", ["status"], unique=False)


def downgrade() -> None:
    op.drop_table("tickets")
    op.drop_table("payment_attachments")
    op.drop_table("payments")
    op.drop_table("order_items")
    op.drop_table("orders")
    op.drop_table("product_media")
    op.drop_table("products_args")
    op.drop_table("products")
    op.drop_table("category_args_keys")
    op.drop_table("categories")
    op.drop_table("users")
