"""add sales deliveries and invoices

Revision ID: 462c7cbefb94
Revises: d0fa339eb939
Create Date: 2026-12-28

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "462c7cbefb94"
down_revision: str | Sequence[str] | None = "d0fa339eb939"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "sales_delivery",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("location_id", sa.Uuid(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=True),
        sa.Column("number", sa.String(length=40), nullable=True),
        sa.Column("delivery_date", sa.Date(), nullable=False),
        sa.Column("time_slot", sa.String(length=100), nullable=True),
        sa.Column("driver_or_fitter", sa.String(length=200), nullable=True),
        sa.Column("delivery_address", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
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
        sa.CheckConstraint(
            "status IN ('draft', 'scheduled', 'posted', 'cancelled')",
            name="ck_sales_delivery_status",
        ),
        sa.ForeignKeyConstraint(["created_by"], ["user_account.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["customer_id"], ["customer.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["location_id"], ["business_location.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "customer_id"], ["customer.tenant_id", "customer.id"]
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "location_id"], ["business_location.tenant_id", "business_location.id"]
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "order_id"], ["sales_order.tenant_id", "sales_order.id"]
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["updated_by"], ["user_account.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id"),
    )
    op.create_index(
        "ix_sales_delivery_customer_id", "sales_delivery", ["customer_id"], unique=False
    )
    op.create_index(
        "ix_sales_delivery_location_id", "sales_delivery", ["location_id"], unique=False
    )
    op.create_index("ix_sales_delivery_order_id", "sales_delivery", ["order_id"], unique=False)
    op.create_index("ix_sales_delivery_tenant_id", "sales_delivery", ["tenant_id"], unique=False)
    op.create_index(
        "uq_sales_delivery_tenant_number_ci",
        "sales_delivery",
        ["tenant_id", sa.literal_column("lower(trim(number))")],
        unique=True,
        postgresql_where=sa.text("number IS NOT NULL"),
    )

    op.create_table(
        "sales_delivery_line",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("delivery_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("unit_id", sa.Uuid(), nullable=False),
        sa.Column("product_name", sa.Text(), nullable=False),
        sa.Column("sku", sa.String(length=80), nullable=True),
        sa.Column("unit_code", sa.String(length=20), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=16, scale=4), nullable=False),
        sa.CheckConstraint("quantity > 0", name="ck_sales_delivery_line_quantity"),
        sa.ForeignKeyConstraint(["delivery_id"], ["sales_delivery.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["product_id"], ["product.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "delivery_id"],
            ["sales_delivery.tenant_id", "sales_delivery.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["tenant_id", "product_id"], ["product.tenant_id", "product.id"]),
        sa.ForeignKeyConstraint(
            ["tenant_id", "unit_id"], ["product_unit.tenant_id", "product_unit.id"]
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["unit_id"], ["product_unit.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_sales_delivery_line_delivery_id", "sales_delivery_line", ["delivery_id"], unique=False
    )
    op.create_index(
        "ix_sales_delivery_line_product_id", "sales_delivery_line", ["product_id"], unique=False
    )

    op.create_table(
        "sales_invoice",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("location_id", sa.Uuid(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=True),
        sa.Column("number", sa.String(length=40), nullable=True),
        sa.Column("invoice_type", sa.String(length=30), nullable=False),
        sa.Column("invoice_date", sa.Date(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("customer_reference", sa.String(length=200), nullable=True),
        sa.Column(
            "prices_include_tax", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("subtotal", sa.Numeric(precision=16, scale=2), nullable=False),
        sa.Column("discount_total", sa.Numeric(precision=16, scale=2), nullable=False),
        sa.Column("tax_total", sa.Numeric(precision=16, scale=2), nullable=False),
        sa.Column("grand_total", sa.Numeric(precision=16, scale=2), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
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
        sa.CheckConstraint(
            "invoice_type IN ('invoice', 'advance_tax_invoice', 'credit_note', 'debit_note')",
            name="ck_sales_invoice_type",
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'posted', 'cancelled')", name="ck_sales_invoice_status"
        ),
        sa.CheckConstraint("discount_total >= 0", name="ck_sales_invoice_discount_total"),
        sa.CheckConstraint("grand_total >= 0", name="ck_sales_invoice_grand_total"),
        sa.CheckConstraint("subtotal >= 0", name="ck_sales_invoice_subtotal"),
        sa.CheckConstraint("tax_total >= 0", name="ck_sales_invoice_tax_total"),
        sa.ForeignKeyConstraint(["created_by"], ["user_account.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["customer_id"], ["customer.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["location_id"], ["business_location.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "customer_id"], ["customer.tenant_id", "customer.id"]
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "location_id"], ["business_location.tenant_id", "business_location.id"]
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "order_id"], ["sales_order.tenant_id", "sales_order.id"]
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["updated_by"], ["user_account.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id"),
    )
    op.create_index("ix_sales_invoice_customer_id", "sales_invoice", ["customer_id"], unique=False)
    op.create_index("ix_sales_invoice_location_id", "sales_invoice", ["location_id"], unique=False)
    op.create_index("ix_sales_invoice_order_id", "sales_invoice", ["order_id"], unique=False)
    op.create_index("ix_sales_invoice_tenant_id", "sales_invoice", ["tenant_id"], unique=False)
    op.create_index(
        "uq_sales_invoice_tenant_number_ci",
        "sales_invoice",
        ["tenant_id", sa.literal_column("lower(trim(number))")],
        unique=True,
        postgresql_where=sa.text("number IS NOT NULL"),
    )

    op.create_table(
        "sales_invoice_line",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("invoice_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("unit_id", sa.Uuid(), nullable=False),
        sa.Column("product_name", sa.Text(), nullable=False),
        sa.Column("sku", sa.String(length=80), nullable=True),
        sa.Column("unit_code", sa.String(length=20), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=16, scale=4), nullable=False),
        sa.Column("unit_price", sa.Numeric(precision=16, scale=2), nullable=False),
        sa.Column("discount_percent", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("vat_code", sa.String(length=2), nullable=True),
        sa.Column("tax_amount", sa.Numeric(precision=16, scale=2), nullable=False),
        sa.Column("line_total", sa.Numeric(precision=16, scale=2), nullable=False),
        sa.CheckConstraint(
            "discount_percent >= 0 AND discount_percent <= 100",
            name="ck_sales_invoice_line_discount",
        ),
        sa.CheckConstraint("line_total >= 0", name="ck_sales_invoice_line_total"),
        sa.CheckConstraint("quantity > 0", name="ck_sales_invoice_line_quantity"),
        sa.CheckConstraint("tax_amount >= 0", name="ck_sales_invoice_line_tax"),
        sa.CheckConstraint("unit_price >= 0", name="ck_sales_invoice_line_unit_price"),
        sa.ForeignKeyConstraint(["invoice_id"], ["sales_invoice.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["product_id"], ["product.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "invoice_id"],
            ["sales_invoice.tenant_id", "sales_invoice.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["tenant_id", "product_id"], ["product.tenant_id", "product.id"]),
        sa.ForeignKeyConstraint(
            ["tenant_id", "unit_id"], ["product_unit.tenant_id", "product_unit.id"]
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["unit_id"], ["product_unit.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "sales_invoice_delivery",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("invoice_id", sa.Uuid(), nullable=False),
        sa.Column("delivery_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["delivery_id"], ["sales_delivery.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["invoice_id"], ["sales_invoice.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "delivery_id"],
            ["sales_delivery.tenant_id", "sales_delivery.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "invoice_id"],
            ["sales_invoice.tenant_id", "sales_invoice.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("tenant_id", "invoice_id", "delivery_id"),
        sa.UniqueConstraint("tenant_id", "invoice_id", "delivery_id"),
    )
    op.create_index(
        "ix_sales_invoice_delivery_delivery_id",
        "sales_invoice_delivery",
        ["delivery_id"],
        unique=False,
    )
    op.create_index(
        "ix_sales_invoice_delivery_invoice_id",
        "sales_invoice_delivery",
        ["invoice_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_sales_invoice_delivery_invoice_id", table_name="sales_invoice_delivery")
    op.drop_index("ix_sales_invoice_delivery_delivery_id", table_name="sales_invoice_delivery")
    op.drop_table("sales_invoice_delivery")
    op.drop_table("sales_invoice_line")
    op.drop_index("uq_sales_invoice_tenant_number_ci", table_name="sales_invoice")
    op.drop_index("ix_sales_invoice_tenant_id", table_name="sales_invoice")
    op.drop_index("ix_sales_invoice_order_id", table_name="sales_invoice")
    op.drop_index("ix_sales_invoice_location_id", table_name="sales_invoice")
    op.drop_index("ix_sales_invoice_customer_id", table_name="sales_invoice")
    op.drop_table("sales_invoice")
    op.drop_index("ix_sales_delivery_line_product_id", table_name="sales_delivery_line")
    op.drop_index("ix_sales_delivery_line_delivery_id", table_name="sales_delivery_line")
    op.drop_table("sales_delivery_line")
    op.drop_index("uq_sales_delivery_tenant_number_ci", table_name="sales_delivery")
    op.drop_index("ix_sales_delivery_tenant_id", table_name="sales_delivery")
    op.drop_index("ix_sales_delivery_order_id", table_name="sales_delivery")
    op.drop_index("ix_sales_delivery_location_id", table_name="sales_delivery")
    op.drop_index("ix_sales_delivery_customer_id", table_name="sales_delivery")
    op.drop_table("sales_delivery")
