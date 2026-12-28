"""Add Phase 2 identity lifecycle and security persistence.

Revision ID: 9c4e7a1d5b2f
Revises: f1b6a2907c4d
Create Date: 2026-12-26
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "9c4e7a1d5b2f"
down_revision: str | None = "f1b6a2907c4d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("tenant", sa.Column("code", sa.String(length=40), nullable=True))
    op.create_unique_constraint("uq_tenant_code", "tenant", ["code"])
    op.create_index(
        "uq_tenant_code_ci",
        "tenant",
        [sa.text("lower(trim(code))")],
        unique=True,
    )

    op.add_column("user_account", sa.Column("password_hash", sa.Text(), nullable=True))
    op.add_column(
        "user_account",
        sa.Column(
            "account_status",
            sa.String(length=20),
            server_default="active",
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "ck_user_account_status",
        "user_account",
        "account_status IN ('pending', 'active', 'disabled')",
    )

    op.add_column(
        "tenant_membership",
        sa.Column(
            "membership_status",
            sa.String(length=20),
            server_default="active",
            nullable=False,
        ),
    )
    op.add_column(
        "tenant_membership",
        sa.Column("login_failure_count", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "tenant_membership",
        sa.Column("login_failure_window_started_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "tenant_membership",
        sa.Column("login_locked_until", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_check_constraint(
        "ck_tenant_membership_status",
        "tenant_membership",
        "membership_status IN ('invited', 'active', 'disabled')",
    )
    op.create_check_constraint(
        "ck_tenant_membership_builtin_role",
        "tenant_membership",
        "role_code IS NULL OR role_code IN "
        "('owner', 'accountant', 'admin', 'auditor', 'cashier', "
        "'expense_manager', 'fleet_manager', 'hr_manager', 'hr_officer', "
        "'internal_auditor', 'marketing_manager', 'sales_executive', 'store_manager')",
    )
    op.create_index(
        "uq_tenant_membership_user_identifier_ci",
        "tenant_membership",
        ["tenant_id", sa.text("lower(trim(user_identifier))")],
        unique=True,
    )

    op.create_table(
        "membership_location",
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("location_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "user_id"],
            ["tenant_membership.tenant_id", "tenant_membership.user_id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "location_id"],
            ["business_location.tenant_id", "business_location.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "user_id", "location_id"),
    )
    op.create_index(
        "ix_membership_location_location",
        "membership_location",
        ["tenant_id", "location_id"],
    )

    op.create_table(
        "auth_session",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("token_digest", sa.String(length=64), nullable=False),
        sa.Column("csrf_token_digest", sa.String(length=64), nullable=False),
        sa.Column("current_location_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "last_activity_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("absolute_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["tenant_id", "user_id"],
            ["tenant_membership.tenant_id", "tenant_membership.user_id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "user_id", "current_location_id"],
            [
                "membership_location.tenant_id",
                "membership_location.user_id",
                "membership_location.location_id",
            ],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_digest"),
    )
    op.create_index("ix_auth_session_user_active", "auth_session", ["user_id", "revoked_at"])
    op.create_index("ix_auth_session_tenant_user", "auth_session", ["tenant_id", "user_id"])

    op.create_table(
        "identity_token",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("purpose", sa.String(length=20), nullable=False),
        sa.Column("token_digest", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "purpose IN ('invite', 'password_reset')",
            name="ck_identity_token_purpose",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "user_id"],
            ["tenant_membership.tenant_id", "tenant_membership.user_id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_digest"),
    )
    op.create_index(
        "ix_identity_token_membership",
        "identity_token",
        ["tenant_id", "user_id", "purpose"],
    )

    op.create_table(
        "security_audit_event",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("target_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("location_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("action", sa.String(length=80), nullable=False),
        sa.Column("result", sa.String(length=20), nullable=False),
        sa.Column("request_id", sa.String(length=64), nullable=False),
        sa.Column("source_ip", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_security_audit_tenant_created",
        "security_audit_event",
        ["tenant_id", "created_at"],
    )
    op.create_index(
        "ix_security_audit_actor_created",
        "security_audit_event",
        ["actor_user_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_security_audit_actor_created", table_name="security_audit_event")
    op.drop_index("ix_security_audit_tenant_created", table_name="security_audit_event")
    op.drop_table("security_audit_event")
    op.drop_index("ix_identity_token_membership", table_name="identity_token")
    op.drop_table("identity_token")
    op.drop_index("ix_auth_session_tenant_user", table_name="auth_session")
    op.drop_index("ix_auth_session_user_active", table_name="auth_session")
    op.drop_table("auth_session")
    op.drop_index("ix_membership_location_location", table_name="membership_location")
    op.drop_table("membership_location")
    op.drop_index(
        "uq_tenant_membership_user_identifier_ci",
        table_name="tenant_membership",
    )
    op.drop_constraint("ck_tenant_membership_status", "tenant_membership", type_="check")
    op.drop_constraint(
        "ck_tenant_membership_builtin_role",
        "tenant_membership",
        type_="check",
    )
    op.drop_column("tenant_membership", "login_locked_until")
    op.drop_column("tenant_membership", "login_failure_window_started_at")
    op.drop_column("tenant_membership", "login_failure_count")
    op.drop_column("tenant_membership", "membership_status")
    op.drop_constraint("ck_user_account_status", "user_account", type_="check")
    op.drop_column("user_account", "account_status")
    op.drop_column("user_account", "password_hash")
    op.drop_constraint("uq_tenant_code", "tenant", type_="unique")
    op.drop_index("uq_tenant_code_ci", table_name="tenant")
    op.drop_column("tenant", "code")
