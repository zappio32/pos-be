"""Add tenant-scoped HR employees.

Revision ID: e8a7f430c21d
Revises: c3a7f19d2e61
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "e8a7f430c21d"
down_revision: str | Sequence[str] | None = "c3a7f19d2e61"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "hr_employee",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("full_name", sa.Text(), nullable=False),
        sa.Column("login_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("employer_registration", sa.Text(), nullable=True),
        sa.Column("visa_sponsor", sa.Text(), nullable=True),
        sa.Column("work_location_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("designation_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("department_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("reports_to_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("joining_date", sa.Date(), nullable=True),
        sa.Column("mobile", sa.String(length=50), nullable=True),
        sa.Column("work_email", sa.Text(), nullable=True),
        sa.Column("nationality", sa.Text(), nullable=True),
        sa.Column("arabic_name", sa.Text(), nullable=True),
        sa.Column("known_as", sa.Text(), nullable=True),
        sa.Column("gender", sa.Text(), nullable=True),
        sa.Column("date_of_birth", sa.Date(), nullable=True),
        sa.Column("marital_status", sa.Text(), nullable=True),
        sa.Column("work_schedule", sa.Text(), nullable=True),
        sa.Column("grade", sa.Text(), nullable=True),
        sa.Column("person_id_in_wps", sa.Text(), nullable=True),
        sa.Column("personal_email", sa.Text(), nullable=True),
        sa.Column("home_address", sa.Text(), nullable=True),
        sa.Column("emergency_contact_name", sa.Text(), nullable=True),
        sa.Column("emergency_contact_phone", sa.String(length=50), nullable=True),
        sa.Column("emergency_relationship", sa.Text(), nullable=True),
        sa.Column("paid_by", sa.Text(), nullable=True),
        sa.Column("bank_or_exchange_house", sa.Text(), nullable=True),
        sa.Column("iban", sa.Text(), nullable=True),
        sa.Column("card_or_account_number", sa.Text(), nullable=True),
        sa.Column("commission_on_own_sales", sa.Numeric(9, 4), nullable=True),
        sa.Column("bank_routing_code", sa.String(length=9), nullable=True),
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
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "login_user_id"],
            ["tenant_membership.tenant_id", "tenant_membership.user_id"],
            name="fk_hr_employee_login_membership",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "work_location_id"],
            ["business_location.tenant_id", "business_location.id"],
            name="fk_hr_employee_work_location_tenant",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "department_id"],
            ["hr_department.tenant_id", "hr_department.id"],
            name="fk_hr_employee_department_tenant",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "designation_id"],
            ["hr_designation.tenant_id", "hr_designation.id"],
            name="fk_hr_employee_designation_tenant",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "reports_to_id"],
            ["hr_employee.tenant_id", "hr_employee.id"],
            name="fk_hr_employee_manager_tenant",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id"),
    )
    op.create_index(
        "ix_hr_employee_tenant_name",
        "hr_employee",
        ["tenant_id", "full_name"],
        unique=False,
    )
    op.create_index(
        "ix_hr_employee_tenant_location",
        "hr_employee",
        ["tenant_id", "work_location_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_hr_employee_tenant_location", table_name="hr_employee")
    op.drop_index("ix_hr_employee_tenant_name", table_name="hr_employee")
    op.drop_table("hr_employee")
