"""Add tenant-scoped HR organization name masters.

Revision ID: c3a7f19d2e61
Revises: 847ff43fc393
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "c3a7f19d2e61"
down_revision: str | Sequence[str] | None = "847ff43fc393"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    for table_name in ("hr_department", "hr_designation"):
        op.create_table(
            table_name,
            sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
            sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
            sa.Column("name", sa.Text(), nullable=False),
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
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("tenant_id", "id"),
        )
        op.create_index(
            f"ix_{table_name}_tenant_id",
            table_name,
            ["tenant_id"],
            unique=False,
        )


def downgrade() -> None:
    for table_name in ("hr_designation", "hr_department"):
        op.drop_index(f"ix_{table_name}_tenant_id", table_name=table_name)
        op.drop_table(table_name)
