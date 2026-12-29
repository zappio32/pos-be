from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from pos_api.db.base import Base


class AccountingAccount(Base):
    __tablename__ = "accounting_account"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        CheckConstraint(
            "account_type IN ('asset', 'liability', 'equity', 'income', 'expense')",
            name="ck_accounting_account_type",
        ),
        ForeignKeyConstraint(
            ("tenant_id", "parent_id"),
            ("accounting_account.tenant_id", "accounting_account.id"),
            ondelete="RESTRICT",
        ),
        Index("ix_accounting_account_tenant_id", "tenant_id"),
        Index(
            "uq_accounting_account_tenant_code_ci",
            "tenant_id",
            text("lower(trim(code))"),
            unique=True,
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False
    )
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    account_type: Mapped[str] = mapped_column(String(20), nullable=False)
    parent_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class AccountingPeriod(Base):
    __tablename__ = "accounting_period"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        UniqueConstraint("tenant_id", "start_date", "end_date"),
        CheckConstraint("end_date >= start_date", name="ck_accounting_period_range"),
        CheckConstraint(
            "status IN ('open', 'closed')",
            name="ck_accounting_period_status",
        ),
        Index("ix_accounting_period_tenant_id", "tenant_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open")
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class JournalEntry(Base):
    __tablename__ = "journal_entry"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        CheckConstraint(
            "entry_type IN ('manual', 'document', 'opening', 'reversal')",
            name="ck_journal_entry_type",
        ),
        CheckConstraint(
            "status IN ('draft', 'posted', 'cancelled')",
            name="ck_journal_entry_status",
        ),
        ForeignKeyConstraint(
            ("tenant_id", "period_id"),
            ("accounting_period.tenant_id", "accounting_period.id"),
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ("tenant_id", "reversal_of_id"),
            ("journal_entry.tenant_id", "journal_entry.id"),
            ondelete="RESTRICT",
        ),
        Index("ix_journal_entry_tenant_id", "tenant_id"),
        Index("ix_journal_entry_period_id", "period_id"),
        Index(
            "uq_journal_entry_tenant_number_ci",
            "tenant_id",
            text("lower(trim(number))"),
            unique=True,
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False
    )
    number: Mapped[str] = mapped_column(String(40), nullable=False)
    entry_date: Mapped[date] = mapped_column(Date, nullable=False)
    period_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    description: Mapped[str | None] = mapped_column(Text)
    entry_type: Mapped[str] = mapped_column(String(20), nullable=False, default="manual")
    source_document_type: Mapped[str | None] = mapped_column(String(40))
    source_document_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    reversal_of_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    posted_by: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("user_account.id", ondelete="RESTRICT")
    )
    created_by: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("user_account.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
    lines: Mapped[list["JournalEntryLine"]] = relationship(
        back_populates="entry",
        cascade="all, delete-orphan",
        foreign_keys="[JournalEntryLine.entry_id]",
    )


class JournalEntryLine(Base):
    __tablename__ = "journal_entry_line"
    __table_args__ = (
        ForeignKeyConstraint(
            ("tenant_id", "entry_id"),
            ("journal_entry.tenant_id", "journal_entry.id"),
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ("tenant_id", "account_id"),
            ("accounting_account.tenant_id", "accounting_account.id"),
            ondelete="RESTRICT",
        ),
        CheckConstraint("debit >= 0", name="ck_journal_entry_line_debit"),
        CheckConstraint("credit >= 0", name="ck_journal_entry_line_credit"),
        CheckConstraint(
            "(debit > 0 AND credit = 0) OR (credit > 0 AND debit = 0)",
            name="ck_journal_entry_line_single_side",
        ),
        Index("ix_journal_entry_line_entry_id", "entry_id"),
        Index("ix_journal_entry_line_account_id", "account_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False
    )
    entry_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("journal_entry.id", ondelete="CASCADE"),
        nullable=False,
    )
    account_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("accounting_account.id", ondelete="RESTRICT"),
        nullable=False,
    )
    debit: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False, default=Decimal("0"))
    credit: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False, default=Decimal("0"))
    description: Mapped[str | None] = mapped_column(Text)
    entry: Mapped[JournalEntry] = relationship(
        back_populates="lines",
        foreign_keys="[JournalEntryLine.entry_id]",
    )


class CustomerReceipt(Base):
    __tablename__ = "customer_receipt"
    __table_args__ = (
        ForeignKeyConstraint(
            ("tenant_id", "customer_id"),
            ("customer.tenant_id", "customer.id"),
        ),
        ForeignKeyConstraint(
            ("tenant_id", "paid_into_account_id"),
            ("accounting_account.tenant_id", "accounting_account.id"),
        ),
        UniqueConstraint("tenant_id", "id"),
        CheckConstraint("amount > 0", name="ck_customer_receipt_amount"),
        CheckConstraint(
            "status IN ('draft', 'posted', 'cancelled')",
            name="ck_customer_receipt_status",
        ),
        Index("ix_customer_receipt_tenant_id", "tenant_id"),
        Index("ix_customer_receipt_customer_id", "customer_id"),
        Index(
            "uq_customer_receipt_tenant_number_ci",
            "tenant_id",
            text("lower(trim(number))"),
            unique=True,
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False
    )
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("customer.id", ondelete="RESTRICT"), nullable=False
    )
    paid_into_account_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("accounting_account.id", ondelete="RESTRICT"),
        nullable=False,
    )
    number: Mapped[str] = mapped_column(String(40), nullable=False)
    receipt_date: Mapped[date] = mapped_column(Date, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False)
    reference: Mapped[str | None] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    posted_by: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("user_account.id", ondelete="RESTRICT")
    )
    created_by: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("user_account.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
    allocations: Mapped[list["CustomerReceiptAllocation"]] = relationship(
        back_populates="receipt",
        cascade="all, delete-orphan",
        foreign_keys="[CustomerReceiptAllocation.receipt_id]",
    )


class CustomerReceiptAllocation(Base):
    __tablename__ = "customer_receipt_allocation"
    __table_args__ = (
        ForeignKeyConstraint(
            ("tenant_id", "receipt_id"),
            ("customer_receipt.tenant_id", "customer_receipt.id"),
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ("tenant_id", "invoice_id"),
            ("sales_invoice.tenant_id", "sales_invoice.id"),
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "receipt_id", "invoice_id"),
        CheckConstraint("amount > 0", name="ck_customer_receipt_allocation_amount"),
        Index("ix_customer_receipt_allocation_receipt_id", "receipt_id"),
        Index("ix_customer_receipt_allocation_invoice_id", "invoice_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False
    )
    receipt_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_receipt.id", ondelete="CASCADE"),
        nullable=False,
    )
    invoice_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("sales_invoice.id", ondelete="RESTRICT"),
        nullable=False,
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False)
    receipt: Mapped[CustomerReceipt] = relationship(
        back_populates="allocations",
        foreign_keys="[CustomerReceiptAllocation.receipt_id]",
    )
