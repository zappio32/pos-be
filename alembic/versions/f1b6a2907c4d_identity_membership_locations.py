"""Add tenant memberships, fixed roles, and typed locations.

Revision ID: f1b6a2907c4d
Revises:
Create Date: 2026-12-26
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "f1b6a2907c4d"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BUILT_IN_ROLES = (
    ("owner", "Owner"),
    ("accountant", "Accountant"),
    ("admin", "Admin"),
    ("auditor", "Auditor"),
    ("cashier", "Cashier"),
    ("expense_manager", "Expense Manager"),
    ("fleet_manager", "Fleet Manager"),
    ("hr_manager", "HR Manager"),
    ("hr_officer", "HR Officer"),
    ("internal_auditor", "Internal Auditor"),
    ("marketing_manager", "Marketing Manager"),
    ("sales_executive", "Sales Executive"),
    ("store_manager", "Store Manager"),
)


def upgrade() -> None:
    op.create_table(
        "tenant",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "user_account",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("email", sa.Text(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "system_role",
        sa.Column("code", sa.String(length=40), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("code"),
        sa.UniqueConstraint("name"),
    )
    op.bulk_insert(
        sa.table(
            "system_role",
            sa.column("code", sa.String(length=40)),
            sa.column("name", sa.Text()),
        ),
        [{"code": code, "name": name} for code, name in BUILT_IN_ROLES],
    )
    op.create_table(
        "tenant_membership",
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_identifier", sa.Text(), nullable=True),
        sa.Column("role_code", sa.String(length=40), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["user_account.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["role_code"], ["system_role.code"]),
        sa.PrimaryKeyConstraint("tenant_id", "user_id"),
    )
    op.create_table(
        "business_location",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("code", sa.Text(), nullable=True),
        sa.Column("location_type", sa.String(length=20), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "location_type IN ('branch', 'store', 'office', 'warehouse')",
            name="ck_business_location_type",
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id"),
    )
    op.create_index(
        "ix_business_location_tenant_id", "business_location", ["tenant_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_business_location_tenant_id", table_name="business_location")
    op.drop_table("business_location")
    op.drop_table("tenant_membership")
    op.drop_table("system_role")
    op.drop_table("user_account")
    op.drop_table("tenant")
