"""Add employee lifecycle fields and employee-linked audit history.

Revision ID: d4b8c2e9f610
Revises: e8a7f430c21d
Create Date: 2026-12-30
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "d4b8c2e9f610"
down_revision: str | Sequence[str] | None = "e8a7f430c21d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("hr_employee", sa.Column("status", sa.String(length=20), nullable=True))
    op.add_column("hr_employee", sa.Column("leaving_date", sa.Date(), nullable=True))
    op.add_column("hr_employee", sa.Column("leaving_reason", sa.Text(), nullable=True))
    op.create_check_constraint(
        "ck_hr_employee_status",
        "hr_employee",
        "status IS NULL OR status IN ('Joining', 'Active', 'Left')",
    )
    op.create_index(
        "ix_hr_employee_tenant_status",
        "hr_employee",
        ["tenant_id", "status"],
        unique=False,
    )

    op.add_column(
        "security_audit_event",
        sa.Column("target_employee_id", sa.Uuid(as_uuid=True), nullable=True),
    )
    op.add_column(
        "security_audit_event",
        sa.Column("details", sa.JSON(), nullable=True),
    )
    op.create_foreign_key(
        "fk_security_audit_employee_tenant",
        "security_audit_event",
        "hr_employee",
        ["tenant_id", "target_employee_id"],
        ["tenant_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_index(
        "ix_security_audit_employee_history",
        "security_audit_event",
        ["tenant_id", "target_employee_id", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_security_audit_employee_history",
        table_name="security_audit_event",
    )
    op.drop_constraint(
        "fk_security_audit_employee_tenant",
        "security_audit_event",
        type_="foreignkey",
    )
    op.drop_column("security_audit_event", "details")
    op.drop_column("security_audit_event", "target_employee_id")

    op.drop_index("ix_hr_employee_tenant_status", table_name="hr_employee")
    op.drop_constraint("ck_hr_employee_status", "hr_employee", type_="check")
    op.drop_column("hr_employee", "leaving_reason")
    op.drop_column("hr_employee", "leaving_date")
    op.drop_column("hr_employee", "status")
