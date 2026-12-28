"""Add company profile and location management.

Revision ID: 02cfb7ef6bc0
Revises: 4d8c2f71a6b0
Create Date: 2026-12-26
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "02cfb7ef6bc0"
down_revision: str | None = "4d8c2f71a6b0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("tenant", sa.Column("name_ar", sa.Text(), nullable=True))
    op.add_column("tenant", sa.Column("contact_email", sa.Text(), nullable=True))
    op.add_column("tenant", sa.Column("contact_phone", sa.String(length=50), nullable=True))
    op.add_column("tenant", sa.Column("registered_address", sa.Text(), nullable=True))
    op.add_column("tenant", sa.Column("vat_trn", sa.String(length=15), nullable=True))
    op.add_column(
        "tenant",
        sa.Column(
            "vat_registered",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )
    op.add_column("tenant", sa.Column("emirate", sa.String(length=30), nullable=True))
    op.add_column("tenant", sa.Column("jurisdiction", sa.String(length=30), nullable=True))
    op.add_column("tenant", sa.Column("business_type", sa.String(length=80), nullable=True))
    op.create_check_constraint(
        "ck_tenant_vat_trn_length",
        "tenant",
        "vat_trn IS NULL OR length(vat_trn) = 15",
    )
    op.create_check_constraint(
        "ck_tenant_emirate",
        "tenant",
        "emirate IS NULL OR emirate IN "
        "('Abu Dhabi', 'Dubai', 'Sharjah', 'Ajman', 'Umm Al Quwain', "
        "'Ras Al Khaimah', 'Fujairah')",
    )
    op.create_check_constraint(
        "ck_tenant_jurisdiction",
        "tenant",
        "jurisdiction IS NULL OR jurisdiction IN "
        "('Mainland', 'Free zone', 'Designated zone')",
    )
    op.create_check_constraint(
        "ck_tenant_business_type",
        "tenant",
        "business_type IS NULL OR business_type IN "
        "('Retail', 'General retail', 'Grocery and supermarket', "
        "'Fashion and apparel', 'Electronics and mobiles', 'Department store', "
        "'Furniture', 'Modular furniture', 'Modular kitchens', 'Tiles and flooring', "
        "'Sanitary ware and bathrooms', 'Building materials')",
    )
    op.add_column("business_location", sa.Column("name_ar", sa.Text(), nullable=True))
    op.add_column("business_location", sa.Column("contact_email", sa.Text(), nullable=True))
    op.add_column(
        "business_location",
        sa.Column("contact_phone", sa.String(length=50), nullable=True),
    )
    op.add_column("business_location", sa.Column("address", sa.Text(), nullable=True))
    op.add_column("business_location", sa.Column("address_ar", sa.Text(), nullable=True))
    op.add_column(
        "business_location",
        sa.Column("emirate", sa.String(length=30), nullable=True),
    )
    op.create_check_constraint(
        "ck_business_location_emirate",
        "business_location",
        "emirate IS NULL OR emirate IN "
        "('Abu Dhabi', 'Dubai', 'Sharjah', 'Ajman', 'Umm Al Quwain', "
        "'Ras Al Khaimah', 'Fujairah')",
    )
    op.create_index(
        "uq_business_location_tenant_code_ci",
        "business_location",
        ["tenant_id", sa.literal_column("lower(trim(code))")],
        unique=True,
        postgresql_where=sa.text("code IS NOT NULL AND trim(code) <> ''"),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_business_location_tenant_code_ci",
        table_name="business_location",
        postgresql_where=sa.text("code IS NOT NULL AND trim(code) <> ''"),
    )
    op.drop_constraint("ck_tenant_business_type", "tenant", type_="check")
    op.drop_constraint("ck_tenant_jurisdiction", "tenant", type_="check")
    op.drop_constraint("ck_tenant_emirate", "tenant", type_="check")
    op.drop_constraint("ck_tenant_vat_trn_length", "tenant", type_="check")
    op.drop_constraint("ck_business_location_emirate", "business_location", type_="check")
    op.drop_column("business_location", "emirate")
    op.drop_column("business_location", "address_ar")
    op.drop_column("business_location", "address")
    op.drop_column("business_location", "contact_phone")
    op.drop_column("business_location", "contact_email")
    op.drop_column("business_location", "name_ar")
    op.drop_column("tenant", "business_type")
    op.drop_column("tenant", "jurisdiction")
    op.drop_column("tenant", "emirate")
    op.drop_column("tenant", "vat_registered")
    op.drop_column("tenant", "vat_trn")
    op.drop_column("tenant", "registered_address")
    op.drop_column("tenant", "contact_phone")
    op.drop_column("tenant", "contact_email")
    op.drop_column("tenant", "name_ar")
