from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class AccountingAccountCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=200)
    account_type: Literal["asset", "liability", "equity", "income", "expense"]
    parent_id: UUID | None = None
    active: bool = True


class AccountingAccountUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=200)
    parent_id: UUID | None = None
    active: bool | None = None


class AccountingAccountResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    code: str
    name: str
    account_type: str
    parent_id: UUID | None
    active: bool


class AccountingAccountListResponse(BaseModel):
    items: list[AccountingAccountResponse]
    total: int


class AccountingPeriodCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)
    start_date: date
    end_date: date


class AccountingPeriodResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    start_date: date
    end_date: date
    status: str


class JournalLineCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    account_id: UUID
    debit: Decimal = Field(default=Decimal("0"), ge=0, decimal_places=2)
    credit: Decimal = Field(default=Decimal("0"), ge=0, decimal_places=2)
    description: str | None = Field(default=None, max_length=4000)

    @model_validator(mode="after")
    def require_one_side(self) -> "JournalLineCreate":
        if (self.debit > 0) == (self.credit > 0):
            raise ValueError("Enter debit or credit, but not both")
        return self


class JournalEntryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    entry_date: date
    period_id: UUID | None = None
    description: str | None = Field(default=None, max_length=4000)
    entry_type: Literal["manual", "opening"] = "manual"
    lines: list[JournalLineCreate] = Field(min_length=2)


class JournalLineResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    account_id: UUID
    debit: Decimal
    credit: Decimal
    description: str | None


class JournalEntryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    number: str
    entry_date: date
    period_id: UUID | None
    description: str | None
    entry_type: str
    source_document_type: str | None
    source_document_id: UUID | None
    reversal_of_id: UUID | None
    status: str
    posted_at: datetime | None = None
    lines: list[JournalLineResponse] = []


class JournalEntryListResponse(BaseModel):
    items: list[JournalEntryResponse]
    total: int


class TrialBalanceRow(BaseModel):
    account_id: UUID
    code: str
    name: str
    account_type: str
    debit: Decimal
    credit: Decimal


class TrialBalanceResponse(BaseModel):
    as_of_date: date
    rows: list[TrialBalanceRow]
    total_debit: Decimal
    total_credit: Decimal
    balanced: bool


class FinancialStatementRow(BaseModel):
    account_id: UUID
    code: str
    name: str
    amount: Decimal


class ProfitLossResponse(BaseModel):
    start_date: date
    end_date: date
    income: list[FinancialStatementRow]
    expenses: list[FinancialStatementRow]
    total_income: Decimal
    total_expense: Decimal
    net_profit: Decimal


class BalanceSheetResponse(BaseModel):
    as_of_date: date
    assets: list[FinancialStatementRow]
    liabilities: list[FinancialStatementRow]
    equity: list[FinancialStatementRow]
    total_assets: Decimal
    total_liabilities: Decimal
    total_equity: Decimal
    balanced: bool


class CustomerReceiptAllocationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    invoice_id: UUID
    amount: Decimal = Field(gt=0, decimal_places=2)


class CustomerReceiptCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customer_id: UUID
    paid_into_account_id: UUID
    receipt_date: date
    amount: Decimal = Field(gt=0, decimal_places=2)
    reference: str | None = Field(default=None, max_length=200)
    allocations: list[CustomerReceiptAllocationCreate] = Field(min_length=1)


class CustomerReceiptAllocationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    invoice_id: UUID
    amount: Decimal


class CustomerReceiptResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    number: str
    customer_id: UUID
    paid_into_account_id: UUID
    receipt_date: date
    amount: Decimal
    reference: str | None
    status: str
    posted_at: datetime | None
    allocations: list[CustomerReceiptAllocationResponse] = []


class CustomerReceiptListResponse(BaseModel):
    items: list[CustomerReceiptResponse]
    total: int
