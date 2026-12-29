from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from pos_api.db.models.accounting import (
    AccountingAccount,
    AccountingPeriod,
    CustomerReceipt,
    CustomerReceiptAllocation,
    JournalEntry,
    JournalEntryLine,
)
from pos_api.db.models.identity import Tenant
from pos_api.db.models.sales import Customer, SalesInvoice
from pos_api.schemas.accounting import (
    AccountingAccountCreate,
    AccountingPeriodCreate,
    JournalEntryCreate,
)

MONEY = Decimal("0.01")


def money(value: Decimal) -> Decimal:
    return value.quantize(MONEY, rounding=ROUND_HALF_UP)


def list_accounts(
    session: Session,
    tenant_id: UUID,
    *,
    search: str | None,
    active: bool | None,
    offset: int,
    limit: int,
) -> tuple[list[AccountingAccount], int]:
    statement = select(AccountingAccount).where(AccountingAccount.tenant_id == tenant_id)
    if search:
        statement = statement.where(
            func.lower(AccountingAccount.code).contains(search.strip().lower())
            | func.lower(AccountingAccount.name).contains(search.strip().lower())
        )
    if active is not None:
        statement = statement.where(AccountingAccount.active.is_(active))
    total = session.scalar(select(func.count()).select_from(statement.subquery())) or 0
    items = list(
        session.scalars(
            statement.order_by(AccountingAccount.code, AccountingAccount.id)
            .offset(offset)
            .limit(limit)
        )
    )
    return items, total


def get_account(
    session: Session,
    tenant_id: UUID,
    account_id: UUID,
) -> AccountingAccount:
    account = session.scalar(
        select(AccountingAccount).where(
            AccountingAccount.id == account_id,
            AccountingAccount.tenant_id == tenant_id,
        )
    )
    if account is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")
    return account


def create_account(
    session: Session,
    tenant_id: UUID,
    body: AccountingAccountCreate,
) -> AccountingAccount:
    code = body.code.strip()
    if session.scalar(
        select(AccountingAccount.id).where(
            AccountingAccount.tenant_id == tenant_id,
            func.lower(func.trim(AccountingAccount.code)) == code.lower(),
        )
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Account code already exists"
        )
    if body.parent_id is not None:
        parent = get_account(session, tenant_id, body.parent_id)
        if parent.account_type != body.account_type:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Parent account must have the same account type",
            )
    account = AccountingAccount(
        tenant_id=tenant_id,
        code=code,
        name=body.name.strip(),
        account_type=body.account_type,
        parent_id=body.parent_id,
        active=body.active,
    )
    session.add(account)
    session.flush()
    return account


def update_account(
    session: Session,
    tenant_id: UUID,
    account_id: UUID,
    changes,
) -> AccountingAccount:
    account = get_account(session, tenant_id, account_id)
    values = changes.model_dump(exclude_unset=True)
    parent_id = values.get("parent_id", account.parent_id)
    if parent_id is not None:
        if parent_id == account.id:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Account cannot be its own parent",
            )
        parent = get_account(session, tenant_id, parent_id)
        if parent.account_type != account.account_type:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Parent account must have the same account type",
            )
        ancestor_id = parent.parent_id
        visited = {account.id, parent.id}
        while ancestor_id is not None:
            if ancestor_id in visited:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="Circular account hierarchy is not allowed",
                )
            visited.add(ancestor_id)
            ancestor = get_account(session, tenant_id, ancestor_id)
            ancestor_id = ancestor.parent_id
    for field, value in values.items():
        setattr(account, field, value)
    session.flush()
    return account


def create_period(
    session: Session,
    tenant_id: UUID,
    body: AccountingPeriodCreate,
) -> AccountingPeriod:
    if body.end_date < body.start_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Period end date must not precede start date",
        )
    overlap = session.scalar(
        select(AccountingPeriod.id)
        .where(
            AccountingPeriod.tenant_id == tenant_id,
            AccountingPeriod.start_date <= body.end_date,
            AccountingPeriod.end_date >= body.start_date,
        )
        .limit(1)
    )
    if overlap is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Accounting period overlaps an existing period",
        )
    period = AccountingPeriod(
        tenant_id=tenant_id,
        name=body.name.strip(),
        start_date=body.start_date,
        end_date=body.end_date,
        status="open",
    )
    session.add(period)
    session.flush()
    return period


def _generate_journal_number(
    session: Session,
    tenant_id: UUID,
) -> str:
    tenant = session.scalar(select(Tenant).where(Tenant.id == tenant_id).with_for_update())
    if tenant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant not found")
    while True:
        number = f"JE-{date.today().strftime('%Y%m%d')}-{uuid4().hex[:6].upper()}"
        exists = session.scalar(
            select(JournalEntry.id).where(
                JournalEntry.tenant_id == tenant_id,
                func.lower(func.trim(JournalEntry.number)) == number.lower(),
            )
        )
        if exists is None:
            return number


def list_entries(
    session: Session,
    tenant_id: UUID,
    *,
    status: str | None,
    entry_type: str | None,
    offset: int,
    limit: int,
) -> tuple[list[JournalEntry], int]:
    statement = (
        select(JournalEntry)
        .options(selectinload(JournalEntry.lines))
        .where(JournalEntry.tenant_id == tenant_id)
    )
    if status:
        statement = statement.where(JournalEntry.status == status)
    if entry_type:
        statement = statement.where(JournalEntry.entry_type == entry_type)
    total = session.scalar(select(func.count()).select_from(statement.subquery())) or 0
    items = list(
        session.scalars(
            statement.order_by(JournalEntry.entry_date.desc(), JournalEntry.number)
            .offset(offset)
            .limit(limit)
        )
    )
    return items, total


def get_entry(
    session: Session,
    tenant_id: UUID,
    entry_id: UUID,
    *,
    for_update: bool = False,
) -> JournalEntry:
    statement = (
        select(JournalEntry)
        .options(selectinload(JournalEntry.lines))
        .where(JournalEntry.id == entry_id, JournalEntry.tenant_id == tenant_id)
    )
    if for_update:
        statement = statement.with_for_update()
    entry = session.scalar(statement)
    if entry is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Journal entry not found")
    return entry


def _period_for_date(
    session: Session,
    tenant_id: UUID,
    entry_date: date,
    period_id: UUID | None,
) -> AccountingPeriod | None:
    if period_id is not None:
        period = session.scalar(
            select(AccountingPeriod).where(
                AccountingPeriod.id == period_id,
                AccountingPeriod.tenant_id == tenant_id,
            )
        )
        if period is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Accounting period not found"
            )
    else:
        period = session.scalar(
            select(AccountingPeriod)
            .where(
                AccountingPeriod.tenant_id == tenant_id,
                AccountingPeriod.start_date <= entry_date,
                AccountingPeriod.end_date >= entry_date,
            )
            .order_by(AccountingPeriod.start_date.desc())
            .limit(1)
        )
    if period is not None:
        if period.status == "closed":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Accounting period is closed",
            )
        if period.start_date > entry_date or period.end_date < entry_date:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Journal date is outside the selected accounting period",
            )
    return period


def create_entry(
    session: Session,
    tenant_id: UUID,
    created_by: UUID,
    body: JournalEntryCreate,
) -> JournalEntry:
    period = _period_for_date(session, tenant_id, body.entry_date, body.period_id)
    total_debit = money(sum((line.debit for line in body.lines), Decimal("0")))
    total_credit = money(sum((line.credit for line in body.lines), Decimal("0")))
    if len(body.lines) < 2:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="A journal entry requires at least two lines",
        )
    if total_debit != total_credit:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Journal entry debit and credit totals must match",
        )
    entry = JournalEntry(
        tenant_id=tenant_id,
        number=_generate_journal_number(session, tenant_id),
        entry_date=body.entry_date,
        period_id=period.id if period is not None else None,
        description=body.description,
        entry_type=body.entry_type,
        status="draft",
        created_by=created_by,
    )
    session.add(entry)
    session.flush()
    for line in body.lines:
        account = get_account(session, tenant_id, line.account_id)
        if not account.active:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Inactive accounts cannot be used",
            )
        session.add(
            JournalEntryLine(
                tenant_id=tenant_id,
                entry_id=entry.id,
                account_id=account.id,
                debit=money(line.debit),
                credit=money(line.credit),
                description=line.description,
            )
        )
    session.flush()
    return entry


def post_entry(
    session: Session,
    tenant_id: UUID,
    entry_id: UUID,
    posted_by: UUID,
) -> JournalEntry:
    entry = get_entry(session, tenant_id, entry_id, for_update=True)
    if entry.status != "draft":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only draft journal entries can be posted",
        )
    _period_for_date(session, tenant_id, entry.entry_date, entry.period_id)
    debit = money(sum((line.debit for line in entry.lines), Decimal("0")))
    credit = money(sum((line.credit for line in entry.lines), Decimal("0")))
    if debit != credit:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Journal entry debit and credit totals must match",
        )
    entry.status = "posted"
    entry.posted_at = datetime.now()
    entry.posted_by = posted_by
    session.flush()
    return entry


def cancel_entry(
    session: Session,
    tenant_id: UUID,
    entry_id: UUID,
) -> JournalEntry:
    entry = get_entry(session, tenant_id, entry_id, for_update=True)
    if entry.status == "posted":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Posted journal entries must be reversed",
        )
    if entry.status == "cancelled":
        return entry
    entry.status = "cancelled"
    session.flush()
    return entry


def reverse_entry(
    session: Session,
    tenant_id: UUID,
    entry_id: UUID,
    reversal_date: date,
    created_by: UUID,
) -> JournalEntry:
    original = get_entry(session, tenant_id, entry_id, for_update=True)
    if original.status != "posted":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only posted journal entries can be reversed",
        )
    existing = session.scalar(
        select(JournalEntry.id)
        .where(
            JournalEntry.tenant_id == tenant_id,
            JournalEntry.reversal_of_id == original.id,
            JournalEntry.status == "posted",
        )
        .limit(1)
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Journal entry has already been reversed",
        )
    period = _period_for_date(session, tenant_id, reversal_date, None)
    reversal = JournalEntry(
        tenant_id=tenant_id,
        number=_generate_journal_number(session, tenant_id),
        entry_date=reversal_date,
        period_id=period.id if period is not None else None,
        description=f"Reversal of {original.number}",
        entry_type="reversal",
        reversal_of_id=original.id,
        status="posted",
        posted_at=datetime.now(),
        posted_by=created_by,
        created_by=created_by,
    )
    session.add(reversal)
    session.flush()
    for line in original.lines:
        session.add(
            JournalEntryLine(
                tenant_id=tenant_id,
                entry_id=reversal.id,
                account_id=line.account_id,
                debit=line.credit,
                credit=line.debit,
                description=f"Reversal of {original.number}",
            )
        )
    session.flush()
    return reversal


def trial_balance(
    session: Session,
    tenant_id: UUID,
    as_of_date: date,
) -> dict:
    rows = session.execute(
        select(
            AccountingAccount.id,
            AccountingAccount.code,
            AccountingAccount.name,
            AccountingAccount.account_type,
            func.coalesce(func.sum(JournalEntryLine.debit), Decimal("0")),
            func.coalesce(func.sum(JournalEntryLine.credit), Decimal("0")),
        )
        .join(JournalEntryLine, JournalEntryLine.account_id == AccountingAccount.id)
        .join(JournalEntry, JournalEntry.id == JournalEntryLine.entry_id)
        .where(
            AccountingAccount.tenant_id == tenant_id,
            JournalEntry.tenant_id == tenant_id,
            JournalEntry.status == "posted",
            JournalEntry.entry_date <= as_of_date,
        )
        .group_by(
            AccountingAccount.id,
            AccountingAccount.code,
            AccountingAccount.name,
            AccountingAccount.account_type,
        )
        .order_by(AccountingAccount.code)
    ).all()
    result_rows = []
    total_debit = Decimal("0")
    total_credit = Decimal("0")
    for row in rows:
        debit = money(row[4])
        credit = money(row[5])
        total_debit += debit
        total_credit += credit
        result_rows.append(
            {
                "account_id": row[0],
                "code": row[1],
                "name": row[2],
                "account_type": row[3],
                "debit": debit,
                "credit": credit,
            }
        )
    total_debit = money(total_debit)
    total_credit = money(total_credit)
    return {
        "as_of_date": as_of_date,
        "rows": result_rows,
        "total_debit": total_debit,
        "total_credit": total_credit,
        "balanced": total_debit == total_credit,
    }


def profit_loss(
    session: Session,
    tenant_id: UUID,
    start_date: date,
    end_date: date,
) -> dict:
    rows = session.execute(
        select(
            AccountingAccount.id,
            AccountingAccount.code,
            AccountingAccount.name,
            AccountingAccount.account_type,
            func.coalesce(func.sum(JournalEntryLine.debit), Decimal("0")),
            func.coalesce(func.sum(JournalEntryLine.credit), Decimal("0")),
        )
        .join(JournalEntryLine, JournalEntryLine.account_id == AccountingAccount.id)
        .join(JournalEntry, JournalEntry.id == JournalEntryLine.entry_id)
        .where(
            AccountingAccount.tenant_id == tenant_id,
            JournalEntry.tenant_id == tenant_id,
            JournalEntry.status == "posted",
            JournalEntry.entry_date >= start_date,
            JournalEntry.entry_date <= end_date,
            AccountingAccount.account_type.in_(("income", "expense")),
        )
        .group_by(
            AccountingAccount.id,
            AccountingAccount.code,
            AccountingAccount.name,
            AccountingAccount.account_type,
        )
        .order_by(AccountingAccount.code)
    ).all()
    income = []
    expenses = []
    total_income = Decimal("0")
    total_expense = Decimal("0")
    for row in rows:
        debit = money(row[4])
        credit = money(row[5])
        if row[3] == "income":
            amount = money(credit - debit)
            total_income += amount
            income.append(
                {
                    "account_id": row[0],
                    "code": row[1],
                    "name": row[2],
                    "amount": amount,
                }
            )
        else:
            amount = money(debit - credit)
            total_expense += amount
            expenses.append(
                {
                    "account_id": row[0],
                    "code": row[1],
                    "name": row[2],
                    "amount": amount,
                }
            )
    total_income = money(total_income)
    total_expense = money(total_expense)
    return {
        "start_date": start_date,
        "end_date": end_date,
        "income": income,
        "expenses": expenses,
        "total_income": total_income,
        "total_expense": total_expense,
        "net_profit": money(total_income - total_expense),
    }


def balance_sheet(
    session: Session,
    tenant_id: UUID,
    as_of_date: date,
) -> dict:
    rows = session.execute(
        select(
            AccountingAccount.id,
            AccountingAccount.code,
            AccountingAccount.name,
            AccountingAccount.account_type,
            func.coalesce(func.sum(JournalEntryLine.debit), Decimal("0")),
            func.coalesce(func.sum(JournalEntryLine.credit), Decimal("0")),
        )
        .join(JournalEntryLine, JournalEntryLine.account_id == AccountingAccount.id)
        .join(JournalEntry, JournalEntry.id == JournalEntryLine.entry_id)
        .where(
            AccountingAccount.tenant_id == tenant_id,
            JournalEntry.tenant_id == tenant_id,
            JournalEntry.status == "posted",
            JournalEntry.entry_date <= as_of_date,
            AccountingAccount.account_type.in_(("asset", "liability", "equity")),
        )
        .group_by(
            AccountingAccount.id,
            AccountingAccount.code,
            AccountingAccount.name,
            AccountingAccount.account_type,
        )
        .order_by(AccountingAccount.code)
    ).all()
    assets = []
    liabilities = []
    equity = []
    total_assets = Decimal("0")
    total_liabilities = Decimal("0")
    total_equity = Decimal("0")
    for row in rows:
        debit = money(row[4])
        credit = money(row[5])
        if row[3] == "asset":
            amount = money(debit - credit)
            total_assets += amount
            assets.append({"account_id": row[0], "code": row[1], "name": row[2], "amount": amount})
        elif row[3] == "liability":
            amount = money(credit - debit)
            total_liabilities += amount
            liabilities.append(
                {"account_id": row[0], "code": row[1], "name": row[2], "amount": amount}
            )
        else:
            amount = money(credit - debit)
            total_equity += amount
            equity.append({"account_id": row[0], "code": row[1], "name": row[2], "amount": amount})
    total_assets = money(total_assets)
    total_liabilities = money(total_liabilities)
    total_equity = money(total_equity)
    return {
        "as_of_date": as_of_date,
        "assets": assets,
        "liabilities": liabilities,
        "equity": equity,
        "total_assets": total_assets,
        "total_liabilities": total_liabilities,
        "total_equity": total_equity,
        "balanced": total_assets == money(total_liabilities + total_equity),
    }


def _generate_receipt_number(
    session: Session,
    tenant_id: UUID,
) -> str:
    tenant = session.scalar(select(Tenant).where(Tenant.id == tenant_id).with_for_update())
    if tenant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant not found")
    while True:
        number = f"CR-{date.today().strftime('%Y%m%d')}-{uuid4().hex[:6].upper()}"
        exists = session.scalar(
            select(CustomerReceipt.id).where(
                CustomerReceipt.tenant_id == tenant_id,
                func.lower(func.trim(CustomerReceipt.number)) == number.lower(),
            )
        )
        if exists is None:
            return number


def list_receipts(
    session: Session,
    tenant_id: UUID,
    *,
    status: str | None,
    offset: int,
    limit: int,
) -> tuple[list[CustomerReceipt], int]:
    statement = (
        select(CustomerReceipt)
        .options(selectinload(CustomerReceipt.allocations))
        .where(CustomerReceipt.tenant_id == tenant_id)
    )
    if status:
        statement = statement.where(CustomerReceipt.status == status)
    total = session.scalar(select(func.count()).select_from(statement.subquery())) or 0
    items = list(
        session.scalars(
            statement.order_by(CustomerReceipt.receipt_date.desc(), CustomerReceipt.number)
            .offset(offset)
            .limit(limit)
        )
    )
    return items, total


def get_receipt(
    session: Session,
    tenant_id: UUID,
    receipt_id: UUID,
    *,
    for_update: bool = False,
) -> CustomerReceipt:
    statement = (
        select(CustomerReceipt)
        .options(selectinload(CustomerReceipt.allocations))
        .where(
            CustomerReceipt.id == receipt_id,
            CustomerReceipt.tenant_id == tenant_id,
        )
    )
    if for_update:
        statement = statement.with_for_update()
    receipt = session.scalar(statement)
    if receipt is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Customer receipt not found"
        )
    return receipt


def _invoice_outstanding(
    session: Session,
    tenant_id: UUID,
    invoice: SalesInvoice,
) -> Decimal:
    allocated = session.scalar(
        select(func.coalesce(func.sum(CustomerReceiptAllocation.amount), Decimal("0")))
        .join(
            CustomerReceipt,
            CustomerReceipt.id == CustomerReceiptAllocation.receipt_id,
        )
        .where(
            CustomerReceiptAllocation.tenant_id == tenant_id,
            CustomerReceiptAllocation.invoice_id == invoice.id,
            CustomerReceipt.status == "posted",
        )
    ) or Decimal("0")
    outstanding = money(invoice.grand_total - allocated)
    return outstanding if outstanding > 0 else Decimal("0")


def create_receipt(
    session: Session,
    tenant_id: UUID,
    created_by: UUID,
    body,
) -> CustomerReceipt:
    customer = session.scalar(
        select(Customer).where(
            Customer.id == body.customer_id,
            Customer.tenant_id == tenant_id,
        )
    )
    if customer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found")
    if not customer.active:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Customer is inactive",
        )
    paid_into = get_account(session, tenant_id, body.paid_into_account_id)
    if not paid_into.active or paid_into.account_type != "asset":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Receipt account must be an active asset account",
        )

    allocation_total = money(
        sum((allocation.amount for allocation in body.allocations), Decimal("0"))
    )
    if allocation_total != money(body.amount):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Receipt amount must equal total invoice allocations",
        )

    receipt = CustomerReceipt(
        tenant_id=tenant_id,
        customer_id=customer.id,
        paid_into_account_id=paid_into.id,
        number=_generate_receipt_number(session, tenant_id),
        receipt_date=body.receipt_date,
        amount=money(body.amount),
        reference=body.reference,
        status="draft",
        created_by=created_by,
    )
    session.add(receipt)
    session.flush()

    seen_invoice_ids: set[UUID] = set()
    for allocation in body.allocations:
        if allocation.invoice_id in seen_invoice_ids:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="An invoice may be allocated only once",
            )
        seen_invoice_ids.add(allocation.invoice_id)
        invoice = session.scalar(
            select(SalesInvoice).where(
                SalesInvoice.id == allocation.invoice_id,
                SalesInvoice.tenant_id == tenant_id,
                SalesInvoice.customer_id == customer.id,
                SalesInvoice.status == "posted",
            )
        )
        if invoice is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Posted customer invoice not found",
            )
        outstanding = _invoice_outstanding(session, tenant_id, invoice)
        if money(allocation.amount) > outstanding:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Allocation exceeds invoice outstanding amount",
            )
        session.add(
            CustomerReceiptAllocation(
                tenant_id=tenant_id,
                receipt_id=receipt.id,
                invoice_id=invoice.id,
                amount=money(allocation.amount),
            )
        )
    session.flush()
    return receipt


def post_receipt(
    session: Session,
    tenant_id: UUID,
    receipt_id: UUID,
    posted_by: UUID,
) -> CustomerReceipt:
    receipt = get_receipt(
        session,
        tenant_id,
        receipt_id,
        for_update=True,
    )
    if receipt.status != "draft":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only draft customer receipts can be posted",
        )
    allocation_total = money(
        sum((allocation.amount for allocation in receipt.allocations), Decimal("0"))
    )
    if allocation_total != money(receipt.amount):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Receipt amount must equal total invoice allocations",
        )
    for allocation in receipt.allocations:
        invoice = session.scalar(
            select(SalesInvoice).where(
                SalesInvoice.id == allocation.invoice_id,
                SalesInvoice.tenant_id == tenant_id,
                SalesInvoice.status == "posted",
            )
        )
        if invoice is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Allocation references an invalid posted invoice",
            )
        outstanding = _invoice_outstanding(session, tenant_id, invoice)
        if money(allocation.amount) > outstanding:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Allocation exceeds invoice outstanding amount",
            )
    receipt.status = "posted"
    receipt.posted_at = datetime.now()
    receipt.posted_by = posted_by
    session.flush()
    return receipt


def cancel_receipt(
    session: Session,
    tenant_id: UUID,
    receipt_id: UUID,
) -> CustomerReceipt:
    receipt = get_receipt(
        session,
        tenant_id,
        receipt_id,
        for_update=True,
    )
    if receipt.status == "posted":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Posted customer receipts require a reversal workflow",
        )
    if receipt.status == "cancelled":
        return receipt
    receipt.status = "cancelled"
    session.flush()
    return receipt
