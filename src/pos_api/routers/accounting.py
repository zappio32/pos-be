from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from pos_api.db.session import get_db_session
from pos_api.dependencies import (
    Principal,
    accounting_cancel_required,
    accounting_manage_required,
    accounting_post_required,
    accounting_read_required,
    require_csrf,
)
from pos_api.schemas.accounting import (
    AccountingAccountCreate,
    AccountingAccountListResponse,
    AccountingAccountResponse,
    AccountingAccountUpdate,
    AccountingPeriodCreate,
    AccountingPeriodResponse,
    BalanceSheetResponse,
    CustomerReceiptCreate,
    CustomerReceiptListResponse,
    CustomerReceiptResponse,
    JournalEntryCreate,
    JournalEntryListResponse,
    JournalEntryResponse,
    ProfitLossResponse,
    TrialBalanceResponse,
)
from pos_api.services.accounting import (
    balance_sheet,
    cancel_entry,
    cancel_receipt,
    create_account,
    create_entry,
    create_period,
    create_receipt,
    get_account,
    get_entry,
    get_receipt,
    list_accounts,
    list_entries,
    list_receipts,
    post_entry,
    post_receipt,
    profit_loss,
    reverse_entry,
    trial_balance,
)
from pos_api.services.audit import record_audit_event

router = APIRouter(prefix="/api/v1/accounting", tags=["accounting"])


def _audit(
    session: Session,
    request: Request,
    principal: Principal,
    action: str,
) -> None:
    record_audit_event(
        session,
        request,
        action=action,
        result="success",
        tenant_id=principal.tenant.id,
        actor_user_id=principal.user.id,
        location_id=principal.auth_session.current_location_id,
    )


@router.get("/accounts", response_model=AccountingAccountListResponse)
def get_accounts(
    search: str | None = None,
    active: bool | None = None,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=200, ge=1, le=500),
    principal: Principal = Depends(accounting_read_required),
    session: Session = Depends(get_db_session),
) -> AccountingAccountListResponse:
    items, total = list_accounts(
        session,
        principal.tenant.id,
        search=search,
        active=active,
        offset=offset,
        limit=limit,
    )
    return AccountingAccountListResponse(
        items=[AccountingAccountResponse.model_validate(row) for row in items],
        total=total,
    )


@router.get("/accounts/{account_id}", response_model=AccountingAccountResponse)
def get_account_detail(
    account_id: UUID,
    principal: Principal = Depends(accounting_read_required),
    session: Session = Depends(get_db_session),
) -> AccountingAccountResponse:
    return AccountingAccountResponse.model_validate(
        get_account(session, principal.tenant.id, account_id)
    )


@router.post(
    "/accounts", response_model=AccountingAccountResponse, status_code=status.HTTP_201_CREATED
)
def post_account(
    body: AccountingAccountCreate,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(accounting_manage_required),
    session: Session = Depends(get_db_session),
) -> AccountingAccountResponse:
    account = create_account(session, principal.tenant.id, body)
    _audit(session, request, principal, "accounting_account.create")
    session.commit()
    session.refresh(account)
    return AccountingAccountResponse.model_validate(account)


@router.patch("/accounts/{account_id}", response_model=AccountingAccountResponse)
def patch_account(
    account_id: UUID,
    body: AccountingAccountUpdate,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(accounting_manage_required),
    session: Session = Depends(get_db_session),
) -> AccountingAccountResponse:
    from pos_api.services.accounting import update_account

    account = update_account(session, principal.tenant.id, account_id, body)
    _audit(session, request, principal, "accounting_account.update")
    session.commit()
    session.refresh(account)
    return AccountingAccountResponse.model_validate(account)


@router.post(
    "/periods", response_model=AccountingPeriodResponse, status_code=status.HTTP_201_CREATED
)
def post_period(
    body: AccountingPeriodCreate,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(accounting_manage_required),
    session: Session = Depends(get_db_session),
) -> AccountingPeriodResponse:
    period = create_period(session, principal.tenant.id, body)
    _audit(session, request, principal, "accounting_period.create")
    session.commit()
    session.refresh(period)
    return AccountingPeriodResponse.model_validate(period)


@router.get("/journal-entries", response_model=JournalEntryListResponse)
def get_entries(
    status_filter: str | None = Query(default=None, alias="status"),
    entry_type: str | None = None,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    principal: Principal = Depends(accounting_read_required),
    session: Session = Depends(get_db_session),
) -> JournalEntryListResponse:
    items, total = list_entries(
        session,
        principal.tenant.id,
        status=status_filter,
        entry_type=entry_type,
        offset=offset,
        limit=limit,
    )
    return JournalEntryListResponse(
        items=[JournalEntryResponse.model_validate(row) for row in items],
        total=total,
    )


@router.get("/journal-entries/{entry_id}", response_model=JournalEntryResponse)
def get_entry_detail(
    entry_id: UUID,
    principal: Principal = Depends(accounting_read_required),
    session: Session = Depends(get_db_session),
) -> JournalEntryResponse:
    entry = get_entry(session, principal.tenant.id, entry_id)
    response = JournalEntryResponse.model_validate(entry)
    response.posted_at = entry.posted_at
    return response


@router.post(
    "/journal-entries",
    response_model=JournalEntryResponse,
    status_code=status.HTTP_201_CREATED,
)
def post_entry_create(
    body: JournalEntryCreate,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(accounting_manage_required),
    session: Session = Depends(get_db_session),
) -> JournalEntryResponse:
    entry = create_entry(session, principal.tenant.id, principal.user.id, body)
    _audit(session, request, principal, "journal_entry.create")
    session.commit()
    session.refresh(entry)
    response = JournalEntryResponse.model_validate(entry)
    response.posted_at = entry.posted_at
    return response


@router.post("/journal-entries/{entry_id}/post", response_model=JournalEntryResponse)
def post_entry_action(
    entry_id: UUID,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(accounting_post_required),
    session: Session = Depends(get_db_session),
) -> JournalEntryResponse:
    entry = post_entry(session, principal.tenant.id, entry_id, principal.user.id)
    _audit(session, request, principal, "journal_entry.post")
    session.commit()
    session.refresh(entry)
    response = JournalEntryResponse.model_validate(entry)
    response.posted_at = entry.posted_at
    return response


@router.post("/journal-entries/{entry_id}/cancel", response_model=JournalEntryResponse)
def cancel_entry_action(
    entry_id: UUID,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(accounting_cancel_required),
    session: Session = Depends(get_db_session),
) -> JournalEntryResponse:
    entry = cancel_entry(session, principal.tenant.id, entry_id)
    _audit(session, request, principal, "journal_entry.cancel")
    session.commit()
    session.refresh(entry)
    response = JournalEntryResponse.model_validate(entry)
    response.posted_at = entry.posted_at
    return response


@router.post("/journal-entries/{entry_id}/reverse", response_model=JournalEntryResponse)
def reverse_entry_action(
    entry_id: UUID,
    reversal_date: date,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(accounting_post_required),
    session: Session = Depends(get_db_session),
) -> JournalEntryResponse:
    entry = reverse_entry(
        session,
        principal.tenant.id,
        entry_id,
        reversal_date,
        principal.user.id,
    )
    _audit(session, request, principal, "journal_entry.reverse")
    session.commit()
    session.refresh(entry)
    response = JournalEntryResponse.model_validate(entry)
    response.posted_at = entry.posted_at
    return response


@router.get("/customer-receipts", response_model=CustomerReceiptListResponse)
def get_customer_receipts(
    status_filter: str | None = Query(default=None, alias="status"),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    principal: Principal = Depends(accounting_read_required),
    session: Session = Depends(get_db_session),
) -> CustomerReceiptListResponse:
    items, total = list_receipts(
        session,
        principal.tenant.id,
        status=status_filter,
        offset=offset,
        limit=limit,
    )
    return CustomerReceiptListResponse(
        items=[CustomerReceiptResponse.model_validate(row) for row in items],
        total=total,
    )


@router.get(
    "/customer-receipts/{receipt_id}",
    response_model=CustomerReceiptResponse,
)
def get_customer_receipt_detail(
    receipt_id: UUID,
    principal: Principal = Depends(accounting_read_required),
    session: Session = Depends(get_db_session),
) -> CustomerReceiptResponse:
    receipt = get_receipt(session, principal.tenant.id, receipt_id)
    return CustomerReceiptResponse.model_validate(receipt)


@router.post(
    "/customer-receipts",
    response_model=CustomerReceiptResponse,
    status_code=status.HTTP_201_CREATED,
)
def post_customer_receipt(
    body: CustomerReceiptCreate,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(accounting_manage_required),
    session: Session = Depends(get_db_session),
) -> CustomerReceiptResponse:
    receipt = create_receipt(
        session,
        principal.tenant.id,
        principal.user.id,
        body,
    )
    _audit(session, request, principal, "customer_receipt.create")
    session.commit()
    session.refresh(receipt)
    return CustomerReceiptResponse.model_validate(receipt)


@router.post(
    "/customer-receipts/{receipt_id}/post",
    response_model=CustomerReceiptResponse,
)
def post_customer_receipt_action(
    receipt_id: UUID,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(accounting_post_required),
    session: Session = Depends(get_db_session),
) -> CustomerReceiptResponse:
    receipt = post_receipt(
        session,
        principal.tenant.id,
        receipt_id,
        principal.user.id,
    )
    _audit(session, request, principal, "customer_receipt.post")
    session.commit()
    session.refresh(receipt)
    return CustomerReceiptResponse.model_validate(receipt)


@router.post(
    "/customer-receipts/{receipt_id}/cancel",
    response_model=CustomerReceiptResponse,
)
def cancel_customer_receipt_action(
    receipt_id: UUID,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(accounting_cancel_required),
    session: Session = Depends(get_db_session),
) -> CustomerReceiptResponse:
    receipt = cancel_receipt(
        session,
        principal.tenant.id,
        receipt_id,
    )
    _audit(session, request, principal, "customer_receipt.cancel")
    session.commit()
    session.refresh(receipt)
    return CustomerReceiptResponse.model_validate(receipt)


@router.get("/reports/trial-balance", response_model=TrialBalanceResponse)
def get_trial_balance(
    as_of_date: date,
    principal: Principal = Depends(accounting_read_required),
    session: Session = Depends(get_db_session),
) -> TrialBalanceResponse:
    return TrialBalanceResponse.model_validate(
        trial_balance(session, principal.tenant.id, as_of_date)
    )


@router.get("/reports/profit-loss", response_model=ProfitLossResponse)
def get_profit_loss(
    start_date: date,
    end_date: date,
    principal: Principal = Depends(accounting_read_required),
    session: Session = Depends(get_db_session),
) -> ProfitLossResponse:
    return ProfitLossResponse.model_validate(
        profit_loss(session, principal.tenant.id, start_date, end_date)
    )


@router.get("/reports/balance-sheet", response_model=BalanceSheetResponse)
def get_balance_sheet(
    as_of_date: date,
    principal: Principal = Depends(accounting_read_required),
    session: Session = Depends(get_db_session),
) -> BalanceSheetResponse:
    return BalanceSheetResponse.model_validate(
        balance_sheet(session, principal.tenant.id, as_of_date)
    )
