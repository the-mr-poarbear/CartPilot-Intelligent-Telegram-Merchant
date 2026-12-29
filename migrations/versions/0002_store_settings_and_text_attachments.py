"""Add store_settings table and widen payment_attachments.attachment to Text.

Revision ID: 0002_store_settings
Revises: 0001_initial_schema
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_store_settings"
down_revision: str | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_BIGINT_FK = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def upgrade() -> None:
    with op.batch_alter_table("payment_attachments") as batch_op:
        batch_op.alter_column(
            "attachment",
            existing_type=sa.String(length=512),
            type_=sa.Text(),
            existing_nullable=False,
        )

    op.create_table(
        "store_settings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("store_name", sa.String(length=120), nullable=False, server_default="CartPilot"),
        sa.Column("card_number", sa.String(length=32), nullable=True),
        sa.Column("card_holder_name", sa.String(length=120), nullable=True),
        sa.Column("bank_name", sa.String(length=120), nullable=True),
        sa.Column("iban", sa.String(length=40), nullable=True),
        sa.Column("payment_instructions", sa.Text(), nullable=True),
        sa.Column("updated_by", _BIGINT_FK, nullable=True),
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
        sa.CheckConstraint("id = 1", name=op.f("ck_store_settings_singleton_row")),
        sa.ForeignKeyConstraint(
            ["updated_by"],
            ["users.id"],
            name=op.f("fk_store_settings_updated_by_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_store_settings")),
    )


def downgrade() -> None:
    op.drop_table("store_settings")

    with op.batch_alter_table("payment_attachments") as batch_op:
        batch_op.alter_column(
            "attachment",
            existing_type=sa.Text(),
            type_=sa.String(length=512),
            existing_nullable=False,
        )
