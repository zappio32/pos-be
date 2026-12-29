"""add accounting foundation

Revision ID: b489221da1d0
Revises: 462c7cbefb94
Create Date: 2026-12-28

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "b489221da1d0"
down_revision: str | Sequence[str] | None = "462c7cbefb94"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "accounting_account",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=40), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("account_type", sa.String(length=20), nullable=False),
        sa.Column("parent_id", sa.Uuid(), nullable=True),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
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
            "account_type IN ('asset', 'liability', 'equity', 'income', 'expense')",
            name="ck_accounting_account_type",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "parent_id"],
            ["accounting_account.tenant_id", "accounting_account.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id"),
    )
    op.create_index(
        "ix_accounting_account_tenant_id",
        "accounting_account",
        ["tenant_id"],
        unique=False,
    )
    op.create_index(
        "uq_accounting_account_tenant_code_ci",
        "accounting_account",
        ["tenant_id", sa.literal_column("lower(trim(code))")],
        unique=True,
    )

    op.create_table(
        "accounting_period",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "end_date >= start_date",
            name="ck_accounting_period_range",
        ),
        sa.CheckConstraint(
            "status IN ('open', 'closed')",
            name="ck_accounting_period_status",
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id"),
        sa.UniqueConstraint("tenant_id", "start_date", "end_date"),
    )
    op.create_index(
        "ix_accounting_period_tenant_id",
        "accounting_period",
        ["tenant_id"],
        unique=False,
    )

    op.create_table(
        "journal_entry",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.String(length=40), nullable=False),
        sa.Column("entry_date", sa.Date(), nullable=False),
        sa.Column("period_id", sa.Uuid(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("entry_type", sa.String(length=20), nullable=False),
        sa.Column("source_document_type", sa.String(length=40), nullable=True),
        sa.Column("source_document_id", sa.Uuid(), nullable=True),
        sa.Column("reversal_of_id", sa.Uuid(), nullable=True),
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
        sa.CheckConstraint(
            "entry_type IN ('manual', 'document', 'opening', 'reversal')",
            name="ck_journal_entry_type",
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'posted', 'cancelled')",
            name="ck_journal_entry_status",
        ),
        sa.ForeignKeyConstraint(["created_by"], ["user_account.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["posted_by"], ["user_account.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "period_id"],
            ["accounting_period.tenant_id", "accounting_period.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "reversal_of_id"],
            ["journal_entry.tenant_id", "journal_entry.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id"),
    )
    op.create_index("ix_journal_entry_period_id", "journal_entry", ["period_id"], unique=False)
    op.create_index("ix_journal_entry_tenant_id", "journal_entry", ["tenant_id"], unique=False)
    op.create_index(
        "uq_journal_entry_tenant_number_ci",
        "journal_entry",
        ["tenant_id", sa.literal_column("lower(trim(number))")],
        unique=True,
    )

    op.create_table(
        "journal_entry_line",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("entry_id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("debit", sa.Numeric(precision=16, scale=2), nullable=False),
        sa.Column("credit", sa.Numeric(precision=16, scale=2), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.CheckConstraint("debit >= 0", name="ck_journal_entry_line_debit"),
        sa.CheckConstraint("credit >= 0", name="ck_journal_entry_line_credit"),
        sa.CheckConstraint(
            "(debit > 0 AND credit = 0) OR (credit > 0 AND debit = 0)",
            name="ck_journal_entry_line_single_side",
        ),
        sa.ForeignKeyConstraint(["entry_id"], ["journal_entry.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["account_id"], ["accounting_account.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "entry_id"],
            ["journal_entry.tenant_id", "journal_entry.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "account_id"],
            ["accounting_account.tenant_id", "accounting_account.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_journal_entry_line_entry_id",
        "journal_entry_line",
        ["entry_id"],
        unique=False,
    )
    op.create_index(
        "ix_journal_entry_line_account_id",
        "journal_entry_line",
        ["account_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_journal_entry_line_account_id",
        table_name="journal_entry_line",
    )
    op.drop_index(
        "ix_journal_entry_line_entry_id",
        table_name="journal_entry_line",
    )
    op.drop_table("journal_entry_line")
    op.drop_index(
        "uq_journal_entry_tenant_number_ci",
        table_name="journal_entry",
    )
    op.drop_index("ix_journal_entry_tenant_id", table_name="journal_entry")
    op.drop_index("ix_journal_entry_period_id", table_name="journal_entry")
    op.drop_table("journal_entry")
    op.drop_index("ix_accounting_period_tenant_id", table_name="accounting_period")
    op.drop_table("accounting_period")
    op.drop_index(
        "uq_accounting_account_tenant_code_ci",
        table_name="accounting_account",
    )
    op.drop_index("ix_accounting_account_tenant_id", table_name="accounting_account")
    op.drop_table("accounting_account")
