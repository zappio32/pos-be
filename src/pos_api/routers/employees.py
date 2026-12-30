from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from pos_api.db.models import Employee
from pos_api.db.session import get_db_session
from pos_api.dependencies import (
    Principal,
    employees_manage_required,
    employees_read_required,
    require_csrf,
)
from pos_api.schemas.employees import (
    EmployeeCreate,
    EmployeeDetailResponse,
    EmployeeHistoryResponse,
    EmployeeJoinInput,
    EmployeeLeavingInput,
    EmployeeListResponse,
    EmployeeOptions,
    EmployeeResponse,
    EmployeeUpdate,
)
from pos_api.services.audit import record_audit_event
from pos_api.services.employees import (
    create_employee,
    employee_options,
    get_employee,
    list_employee_history,
    list_employees,
    mark_employee_joined,
    record_employee_leaving,
    update_employee,
)
from pos_api.services.permissions import has_permission

router = APIRouter(prefix="/api/v1/employees", tags=["employees"])
PAYMENT_FIELDS = (
    "paid_by",
    "bank_or_exchange_house",
    "iban",
    "card_or_account_number",
    "commission_on_own_sales",
    "bank_routing_code",
)


def _record_denied_pay_access(
    session: Session,
    request: Request,
    principal: Principal,
) -> None:
    record_audit_event(
        session,
        request,
        action="access.employees.pay",
        result="denied",
        tenant_id=principal.tenant.id,
        actor_user_id=principal.user.id,
        location_id=principal.auth_session.current_location_id,
    )
    session.commit()
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Insufficient permission to manage salary payment details",
    )


@router.get("/options", response_model=EmployeeOptions)
def get_employee_options(
    principal: Principal = Depends(employees_manage_required),
    session: Session = Depends(get_db_session),
) -> EmployeeOptions:
    return employee_options(session, principal)


@router.get("", response_model=EmployeeListResponse)
def get_employees(
    principal: Principal = Depends(employees_read_required),
    session: Session = Depends(get_db_session),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    q: str | None = Query(default=None, max_length=100),
    search: str | None = Query(default=None, max_length=100),
    show: str | None = Query(
        default=None,
        pattern="^(current|ONBOARDING|ACTIVE|LEFT|all)$",
    ),
) -> EmployeeListResponse:
    return list_employees(
        session,
        principal,
        search=q if q is not None else search,
        show=show,
        offset=offset,
        limit=limit,
    )


@router.get(
    "/{employee_id}",
    response_model=EmployeeDetailResponse,
    response_model_exclude_unset=True,
)
def get_employee_by_id(
    employee_id: UUID,
    principal: Principal = Depends(employees_read_required),
    session: Session = Depends(get_db_session),
) -> EmployeeDetailResponse:
    return get_employee(session, principal, employee_id)


@router.get("/{employee_id}/history", response_model=EmployeeHistoryResponse)
def get_employee_history(
    employee_id: UUID,
    principal: Principal = Depends(employees_read_required),
    session: Session = Depends(get_db_session),
) -> EmployeeHistoryResponse:
    return list_employee_history(session, principal, employee_id)


@router.post(
    "/{employee_id}/mark-as-joined",
    response_model=EmployeeDetailResponse,
    response_model_exclude_unset=True,
)
def post_mark_employee_joined(
    employee_id: UUID,
    body: EmployeeJoinInput,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(employees_manage_required),
    session: Session = Depends(get_db_session),
) -> EmployeeDetailResponse:
    try:
        employee = mark_employee_joined(
            session,
            principal,
            employee_id,
            body.first_working_day,
        )
        record_audit_event(
            session,
            request,
            action="employee.joined",
            result="success",
            tenant_id=principal.tenant.id,
            actor_user_id=principal.user.id,
            target_employee_id=employee.id,
            location_id=principal.auth_session.current_location_id,
            details={"first_working_day": body.first_working_day.isoformat()},
        )
        session.commit()
        return get_employee(session, principal, employee_id)
    except IntegrityError as error:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Employee lifecycle update could not be saved",
        ) from error


@router.post(
    "/{employee_id}/record-leaving",
    response_model=EmployeeDetailResponse,
    response_model_exclude_unset=True,
)
def post_record_employee_leaving(
    employee_id: UUID,
    body: EmployeeLeavingInput,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(employees_manage_required),
    session: Session = Depends(get_db_session),
) -> EmployeeDetailResponse:
    try:
        employee = record_employee_leaving(
            session,
            principal,
            employee_id,
            body.last_working_day,
            body.reason,
        )
        record_audit_event(
            session,
            request,
            action="employee.left",
            result="success",
            tenant_id=principal.tenant.id,
            actor_user_id=principal.user.id,
            target_employee_id=employee.id,
            location_id=principal.auth_session.current_location_id,
            details={"last_working_day": body.last_working_day.isoformat()},
        )
        session.commit()
        return get_employee(session, principal, employee_id)
    except IntegrityError as error:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Employee lifecycle update could not be saved",
        ) from error


@router.patch("/{employee_id}", response_model=EmployeeResponse)
def patch_employee(
    employee_id: UUID,
    body: EmployeeUpdate,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(employees_manage_required),
    session: Session = Depends(get_db_session),
) -> Employee:
    try:
        if set(body.model_fields_set).intersection(PAYMENT_FIELDS) and not has_permission(
            principal.membership.role_code, "employees.pay"
        ):
            _record_denied_pay_access(session, request, principal)
        previous_login_user_id = None
        if "login_user_id" in body.model_fields_set:
            previous_login_user_id = get_employee(
                session,
                principal,
                employee_id,
            ).login_user_id
        employee = update_employee(session, principal, employee_id, body)
        record_audit_event(
            session,
            request,
            action="employee.update",
            result="success",
            tenant_id=principal.tenant.id,
            actor_user_id=principal.user.id,
            target_employee_id=employee.id,
            location_id=principal.auth_session.current_location_id,
            details={"changed_fields": sorted(body.model_fields_set)},
        )
        if (
            "login_user_id" in body.model_fields_set
            and employee.login_user_id is not None
            and employee.login_user_id != previous_login_user_id
        ):
            record_audit_event(
                session,
                request,
                action="employee.login_linked",
                result="success",
                tenant_id=principal.tenant.id,
                actor_user_id=principal.user.id,
                target_employee_id=employee.id,
                location_id=principal.auth_session.current_location_id,
            )
        session.commit()
        session.refresh(employee)
        return employee
    except IntegrityError as error:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Employee references are invalid for this tenant",
        ) from error


@router.post("", response_model=EmployeeResponse, status_code=status.HTTP_201_CREATED)
def post_employee(
    body: EmployeeCreate,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(employees_manage_required),
    session: Session = Depends(get_db_session),
) -> Employee:
    try:
        payment_values = tuple(getattr(body, field) for field in PAYMENT_FIELDS)
        has_payment_data = any(
            value is not None and (not isinstance(value, str) or bool(value.strip()))
            for value in payment_values
        )
        if has_payment_data and not has_permission(
            principal.membership.role_code, "employees.pay"
        ):
            _record_denied_pay_access(session, request, principal)
        employee = create_employee(session, principal, body)
        record_audit_event(
            session,
            request,
            action="employee.create",
            result="success",
            tenant_id=principal.tenant.id,
            actor_user_id=principal.user.id,
            target_employee_id=employee.id,
            location_id=principal.auth_session.current_location_id,
            details={"status": "Joining"},
        )
        if employee.login_user_id is not None:
            record_audit_event(
                session,
                request,
                action="employee.login_linked",
                result="success",
                tenant_id=principal.tenant.id,
                actor_user_id=principal.user.id,
                target_employee_id=employee.id,
                location_id=principal.auth_session.current_location_id,
            )
        session.commit()
        session.refresh(employee)
        return employee
    except IntegrityError as error:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Employee references are invalid for this tenant",
        ) from error
