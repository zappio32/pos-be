"""Allow Owners to select any active location within their tenant.

Revision ID: 4d8c2f71a6b0
Revises: 9c4e7a1d5b2f
Create Date: 2026-12-26
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "4d8c2f71a6b0"
down_revision: str | None = "9c4e7a1d5b2f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint(
        "auth_session_tenant_id_user_id_current_location_id_fkey",
        "auth_session",
        type_="foreignkey",
    )
    op.create_foreign_key(
        "fk_auth_session_location_tenant",
        "auth_session",
        "business_location",
        ["tenant_id", "current_location_id"],
        ["tenant_id", "id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            "UPDATE auth_session AS auth "
            "SET current_location_id = NULL "
            "WHERE auth.current_location_id IS NOT NULL "
            "AND NOT EXISTS ("
            "SELECT 1 FROM membership_location AS grant_row "
            "WHERE grant_row.tenant_id = auth.tenant_id "
            "AND grant_row.user_id = auth.user_id "
            "AND grant_row.location_id = auth.current_location_id"
            ")"
        )
    )
    op.drop_constraint(
        "fk_auth_session_location_tenant",
        "auth_session",
        type_="foreignkey",
    )
    op.create_foreign_key(
        "auth_session_tenant_id_user_id_current_location_id_fkey",
        "auth_session",
        "membership_location",
        ["tenant_id", "user_id", "current_location_id"],
        ["tenant_id", "user_id", "location_id"],
        ondelete="CASCADE",
    )
