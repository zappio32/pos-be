"""add customer receipt allocations

Revision ID: 847ff43fc393
Revises: b489221da1d0
Create Date: 2026-12-28

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "847ff43fc393"
down_revision: str | Sequence[str] | None = "b489221da1d0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "customer_receipt",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("paid_into_account_id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.String(length=40), nullable=False),
        sa.Column("receipt_date", sa.Date(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=16, scale=2), nullable=False),
        sa.Column("reference", sa.String(length=200), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("posted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("posted_by", sa.Uuid(), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("amount > 0", name="ck_customer_receipt_amount"),
        sa.CheckConstraint(
            "status IN ('draft', 'posted', 'cancelled')",
            name="ck_customer_receipt_status",
        ),
        sa.ForeignKeyConstraint(["customer_id"], ["customer.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "customer_id"],
            ["customer.tenant_id", "customer.id"],
        ),
        sa.ForeignKeyConstraint(
            ["paid_into_account_id"],
            ["accounting_account.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "paid_into_account_id"],
            ["accounting_account.tenant_id", "accounting_account.id"],
        ),
        sa.ForeignKeyConstraint(["posted_by"], ["user_account.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by"], ["user_account.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id"),
    )
    op.create_index(
        "ix_customer_receipt_tenant_id",
        "customer_receipt",
        ["tenant_id"],
        unique=False,
    )
    op.create_index(
        "ix_customer_receipt_customer_id",
        "customer_receipt",
        ["customer_id"],
        unique=False,
    )
    op.create_index(
        "uq_customer_receipt_tenant_number_ci",
        "customer_receipt",
        ["tenant_id", sa.literal_column("lower(trim(number))")],
        unique=True,
    )

    op.create_table(
        "customer_receipt_allocation",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("receipt_id", sa.Uuid(), nullable=False),
        sa.Column("invoice_id", sa.Uuid(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=16, scale=2), nullable=False),
        sa.CheckConstraint(
            "amount > 0",
            name="ck_customer_receipt_allocation_amount",
        ),
        sa.ForeignKeyConstraint(
            ["receipt_id"],
            ["customer_receipt.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "receipt_id"],
            ["customer_receipt.tenant_id", "customer_receipt.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["invoice_id"],
            ["sales_invoice.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "invoice_id"],
            ["sales_invoice.tenant_id", "sales_invoice.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "receipt_id", "invoice_id"),
    )
    op.create_index(
        "ix_customer_receipt_allocation_receipt_id",
        "customer_receipt_allocation",
        ["receipt_id"],
        unique=False,
    )
    op.create_index(
        "ix_customer_receipt_allocation_invoice_id",
        "customer_receipt_allocation",
        ["invoice_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_customer_receipt_allocation_invoice_id",
        table_name="customer_receipt_allocation",
    )
    op.drop_index(
        "ix_customer_receipt_allocation_receipt_id",
        table_name="customer_receipt_allocation",
    )
    op.drop_table("customer_receipt_allocation")
    op.drop_index(
        "uq_customer_receipt_tenant_number_ci",
        table_name="customer_receipt",
    )
    op.drop_index("ix_customer_receipt_customer_id", table_name="customer_receipt")
    op.drop_index("ix_customer_receipt_tenant_id", table_name="customer_receipt")
    op.drop_table("customer_receipt")
