from datetime import date
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import and_, desc, func, or_, select
from sqlalchemy.orm import Session, aliased

from pos_api.db.models import (
    BusinessLocation,
    Employee,
    HRDepartment,
    HRDesignation,
    MembershipLocation,
    SecurityAuditEvent,
    TenantMembership,
    UserAccount,
)
from pos_api.dependencies import Principal
from pos_api.schemas.employees import (
    EmployeeCreate,
    EmployeeDetailResponse,
    EmployeeHistoryEvent,
    EmployeeHistoryResponse,
    EmployeeListItem,
    EmployeeListResponse,
    EmployeeLoginReference,
    EmployeeOptions,
    EmployeeReference,
    EmployeeStatus,
    EmployeeUpdate,
)
from pos_api.services.identity import allowed_location_ids
from pos_api.services.permissions import has_permission


def _validate_reference(
    session: Session,
    model: type[BusinessLocation] | type[HRDepartment] | type[HRDesignation] | type[Employee],
    tenant_id: UUID,
    reference_id: UUID | None,
    label: str,
) -> None:
    if reference_id is not None and session.scalar(
        select(model.id).where(model.id == reference_id, model.tenant_id == tenant_id)
    ) is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"{label} must belong to this tenant",
        )


def _ensure_login_belongs_to_tenant(
    session: Session,
    tenant_id: UUID,
    user_id: UUID | None,
) -> None:
    if user_id is None:
        return
    valid_user_id = session.scalar(
        select(TenantMembership.user_id)
        .join(UserAccount, UserAccount.id == TenantMembership.user_id)
        .where(
            TenantMembership.tenant_id == tenant_id,
            TenantMembership.user_id == user_id,
            TenantMembership.membership_status == "active",
            UserAccount.account_status == "active",
        )
    )
    if valid_user_id is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Login must be an active user in this tenant",
        )


def _ensure_login_location_scope(
    session: Session,
    tenant_id: UUID,
    user_id: UUID | None,
    allowed_ids: set[UUID] | None,
) -> None:
    if user_id is None or allowed_ids is None:
        return
    user_location_ids = set(
        session.scalars(
            select(MembershipLocation.location_id).where(
                MembershipLocation.tenant_id == tenant_id,
                MembershipLocation.user_id == user_id,
            )
        )
    )
    if not user_location_ids.intersection(allowed_ids) or not user_location_ids.issubset(
        allowed_ids
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Login is outside your assigned locations",
        )


def _ensure_location_scope(location_id: UUID | None, allowed_ids: set[UUID] | None) -> None:
    if location_id is not None and allowed_ids is not None and location_id not in allowed_ids:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Work location is outside your assigned locations",
        )


def create_employee(
    session: Session,
    principal: Principal,
    values: EmployeeCreate,
) -> Employee:
    tenant_id = principal.tenant.id
    allowed_ids = allowed_location_ids(
        session,
        tenant_id,
        principal.user.id,
        principal.membership.role_code,
    )
    _ensure_location_scope(values.work_location_id, allowed_ids)
    _ensure_login_belongs_to_tenant(session, tenant_id, values.login_user_id)
    _ensure_login_location_scope(
        session,
        tenant_id,
        values.login_user_id,
        allowed_ids,
    )
    if values.work_location_id is not None and session.scalar(
        select(BusinessLocation.id).where(
            BusinessLocation.id == values.work_location_id,
            BusinessLocation.tenant_id == tenant_id,
            BusinessLocation.active.is_(True),
        )
    ) is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Work location must be active and belong to this tenant",
        )
    _validate_reference(session, HRDepartment, tenant_id, values.department_id, "Department")
    _validate_reference(session, HRDesignation, tenant_id, values.designation_id, "Designation")
    _validate_reference(session, Employee, tenant_id, values.reports_to_id, "Reports to")
    if values.reports_to_id is not None and allowed_ids is not None:
        manager_location_id = session.scalar(
            select(Employee.work_location_id).where(
                Employee.id == values.reports_to_id,
                Employee.tenant_id == tenant_id,
            )
        )
        if manager_location_id is not None and manager_location_id not in allowed_ids:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Reports to is outside your assigned locations",
            )

    employee = Employee(
        tenant_id=tenant_id,
        status="Joining",
        **values.model_dump(),
    )
    session.add(employee)
    session.flush()
    return employee


def update_employee(
    session: Session,
    principal: Principal,
    employee_id: UUID,
    values: EmployeeUpdate,
) -> Employee:
    tenant_id = principal.tenant.id
    allowed_ids = allowed_location_ids(
        session,
        tenant_id,
        principal.user.id,
        principal.membership.role_code,
    )
    conditions = [Employee.tenant_id == tenant_id, Employee.id == employee_id]
    if allowed_ids is not None:
        conditions.append(
            or_(Employee.work_location_id.in_(allowed_ids), Employee.work_location_id.is_(None))
        )
    employee = session.scalar(select(Employee).where(*conditions).with_for_update())
    if employee is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Employee not found",
        )

    changes = values.model_dump(exclude_unset=True)
    if "work_location_id" in changes:
        _ensure_location_scope(changes["work_location_id"], allowed_ids)
        if changes["work_location_id"] is not None and session.scalar(
            select(BusinessLocation.id).where(
                BusinessLocation.id == changes["work_location_id"],
                BusinessLocation.tenant_id == tenant_id,
                BusinessLocation.active.is_(True),
            )
        ) is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Work location must be active and belong to this tenant",
            )
    if "login_user_id" in changes:
        _ensure_login_belongs_to_tenant(session, tenant_id, changes["login_user_id"])
        _ensure_login_location_scope(
            session,
            tenant_id,
            changes["login_user_id"],
            allowed_ids,
        )
    if "department_id" in changes:
        _validate_reference(
            session,
            HRDepartment,
            tenant_id,
            changes["department_id"],
            "Department",
        )
    if "designation_id" in changes:
        _validate_reference(
            session, HRDesignation, tenant_id, changes["designation_id"], "Designation"
        )
    if "reports_to_id" in changes:
        if changes["reports_to_id"] == employee.id:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="An employee cannot report to themselves",
            )
        _validate_reference(session, Employee, tenant_id, changes["reports_to_id"], "Reports to")
        if changes["reports_to_id"] is not None and allowed_ids is not None:
            manager_location_id = session.scalar(
                select(Employee.work_location_id).where(
                    Employee.id == changes["reports_to_id"],
                    Employee.tenant_id == tenant_id,
                )
            )
            if manager_location_id is not None and manager_location_id not in allowed_ids:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Reports to is outside your assigned locations",
                )

    for field, value in changes.items():
        setattr(employee, field, value)
    session.flush()
    return employee


def _get_employee_in_scope(
    session: Session,
    principal: Principal,
    employee_id: UUID,
    *,
    lock: bool = False,
) -> Employee:
    conditions = [
        Employee.tenant_id == principal.tenant.id,
        Employee.id == employee_id,
    ]
    allowed_ids = allowed_location_ids(
        session,
        principal.tenant.id,
        principal.user.id,
        principal.membership.role_code,
    )
    if allowed_ids is not None:
        conditions.append(
            or_(Employee.work_location_id.in_(allowed_ids), Employee.work_location_id.is_(None))
        )
    query = select(Employee).where(*conditions)
    if lock:
        query = query.with_for_update()
    employee = session.scalar(query)
    if employee is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Employee not found",
        )
    return employee


def mark_employee_joined(
    session: Session,
    principal: Principal,
    employee_id: UUID,
    first_working_day: date,
) -> Employee:
    employee = _get_employee_in_scope(session, principal, employee_id, lock=True)
    if employee.status != "Joining":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only employees with Joining status can be marked as joined",
        )
    employee.status = "Active"
    employee.joining_date = first_working_day
    session.flush()
    return employee


def record_employee_leaving(
    session: Session,
    principal: Principal,
    employee_id: UUID,
    last_working_day: date,
    reason: str,
) -> Employee:
    employee = _get_employee_in_scope(session, principal, employee_id, lock=True)
    if employee.status not in ("Joining", "Active"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only Joining or Active employees can be recorded as leaving",
        )
    employee.status = "Left"
    employee.leaving_date = last_working_day
    employee.leaving_reason = reason
    session.flush()
    return employee


def list_employees(
    session: Session,
    principal: Principal,
    *,
    search: str | None,
    show: str | None,
    offset: int,
    limit: int,
) -> EmployeeListResponse:
    conditions = [Employee.tenant_id == principal.tenant.id]
    allowed_ids = allowed_location_ids(
        session,
        principal.tenant.id,
        principal.user.id,
        principal.membership.role_code,
    )
    if allowed_ids is not None:
        conditions.append(
            or_(Employee.work_location_id.in_(allowed_ids), Employee.work_location_id.is_(None))
        )
    if search:
        conditions.append(Employee.full_name.ilike(f"%{search.strip()}%"))
    status_by_filter: dict[str, EmployeeStatus] = {
        "ONBOARDING": "Joining",
        "ACTIVE": "Active",
        "LEFT": "Left",
    }
    if show == "current":
        conditions.append(
            or_(
                Employee.status.in_(("Joining", "Active")),
                Employee.status.is_(None),
            )
        )
    elif show in status_by_filter:
        conditions.append(Employee.status == status_by_filter[show])

    total = session.scalar(
        select(func.count()).select_from(Employee).where(*conditions)
    ) or 0
    rows = session.execute(
        select(
            Employee,
            HRDesignation.name,
            HRDepartment.name,
            BusinessLocation.name,
        )
        .outerjoin(
            HRDesignation,
            (HRDesignation.tenant_id == Employee.tenant_id)
            & (HRDesignation.id == Employee.designation_id),
        )
        .outerjoin(
            HRDepartment,
            (HRDepartment.tenant_id == Employee.tenant_id)
            & (HRDepartment.id == Employee.department_id),
        )
        .outerjoin(
            BusinessLocation,
            (BusinessLocation.tenant_id == Employee.tenant_id)
            & (BusinessLocation.id == Employee.work_location_id),
        )
        .where(*conditions)
        .order_by(Employee.full_name, Employee.id)
        .offset(offset)
        .limit(limit)
    )
    return EmployeeListResponse(
        items=[
            EmployeeListItem(
                id=employee.id,
                full_name=employee.full_name,
                designation_name=designation_name,
                department_name=department_name,
                work_location_name=location_name,
                status=employee.status,
                joining_date=employee.joining_date,
            )
            for employee, designation_name, department_name, location_name in rows
        ],
        offset=offset,
        limit=limit,
        total=total,
    )


def get_employee(
    session: Session,
    principal: Principal,
    employee_id: UUID,
) -> EmployeeDetailResponse:
    tenant_id = principal.tenant.id
    conditions = [Employee.tenant_id == tenant_id, Employee.id == employee_id]
    allowed_ids = allowed_location_ids(
        session,
        tenant_id,
        principal.user.id,
        principal.membership.role_code,
    )
    if allowed_ids is not None:
        conditions.append(
            or_(Employee.work_location_id.in_(allowed_ids), Employee.work_location_id.is_(None))
        )

    manager = aliased(Employee)
    manager_conditions = [
        manager.tenant_id == Employee.tenant_id,
        manager.id == Employee.reports_to_id,
    ]
    if allowed_ids is not None:
        manager_conditions.append(
            or_(manager.work_location_id.in_(allowed_ids), manager.work_location_id.is_(None))
        )
    row = session.execute(
        select(
            Employee,
            manager.full_name,
            HRDesignation.name,
            HRDepartment.name,
            BusinessLocation.name,
        )
        .outerjoin(manager, and_(*manager_conditions))
        .outerjoin(
            HRDesignation,
            (HRDesignation.tenant_id == Employee.tenant_id)
            & (HRDesignation.id == Employee.designation_id),
        )
        .outerjoin(
            HRDepartment,
            (HRDepartment.tenant_id == Employee.tenant_id)
            & (HRDepartment.id == Employee.department_id),
        )
        .outerjoin(
            BusinessLocation,
            (BusinessLocation.tenant_id == Employee.tenant_id)
            & (BusinessLocation.id == Employee.work_location_id),
        )
        .where(*conditions)
    ).one_or_none()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Employee not found",
        )

    employee, reports_to_name, designation_name, department_name, location_name = row
    result: dict[str, object] = {
        "id": employee.id,
        "full_name": employee.full_name,
        "reports_to_name": reports_to_name,
        "designation_name": designation_name,
        "department_name": department_name,
        "work_location_name": location_name,
        "status": employee.status,
        "joining_date": employee.joining_date,
        "leaving_date": employee.leaving_date,
        "mobile": employee.mobile,
        "work_email": employee.work_email,
        "employer_registration": employee.employer_registration,
        "visa_sponsor": employee.visa_sponsor,
        "nationality": employee.nationality,
        "grade": employee.grade,
    }
    if has_permission(principal.membership.role_code, "employees.manage"):
        result.update(
            {
                "leaving_reason": employee.leaving_reason,
                "login_user_id": employee.login_user_id,
                "work_location_id": employee.work_location_id,
                "designation_id": employee.designation_id,
                "department_id": employee.department_id,
                "reports_to_id": employee.reports_to_id,
                "arabic_name": employee.arabic_name,
                "known_as": employee.known_as,
                "gender": employee.gender,
                "date_of_birth": employee.date_of_birth,
                "marital_status": employee.marital_status,
                "work_schedule": employee.work_schedule,
                "person_id_in_wps": employee.person_id_in_wps,
                "personal_email": employee.personal_email,
                "home_address": employee.home_address,
                "emergency_contact_name": employee.emergency_contact_name,
                "emergency_contact_phone": employee.emergency_contact_phone,
                "emergency_relationship": employee.emergency_relationship,
            }
        )
    if has_permission(principal.membership.role_code, "employees.pay"):
        result.update(
            {
                "paid_by": employee.paid_by,
                "bank_or_exchange_house": employee.bank_or_exchange_house,
                "iban": employee.iban,
                "card_or_account_number": employee.card_or_account_number,
                "commission_on_own_sales": employee.commission_on_own_sales,
                "bank_routing_code": employee.bank_routing_code,
            }
        )
    return EmployeeDetailResponse(**result)


def list_employee_history(
    session: Session,
    principal: Principal,
    employee_id: UUID,
) -> EmployeeHistoryResponse:
    _get_employee_in_scope(session, principal, employee_id)
    allowed_ids = allowed_location_ids(
        session,
        principal.tenant.id,
        principal.user.id,
        principal.membership.role_code,
    )
    conditions = [
        SecurityAuditEvent.tenant_id == principal.tenant.id,
        SecurityAuditEvent.target_employee_id == employee_id,
        SecurityAuditEvent.result == "success",
    ]
    if allowed_ids is not None:
        conditions.append(
            or_(
                SecurityAuditEvent.location_id.in_(allowed_ids),
                SecurityAuditEvent.location_id.is_(None),
            )
        )
    rows = session.execute(
        select(SecurityAuditEvent, UserAccount.name)
        .outerjoin(UserAccount, UserAccount.id == SecurityAuditEvent.actor_user_id)
        .where(*conditions)
        .order_by(desc(SecurityAuditEvent.created_at), desc(SecurityAuditEvent.id))
    )
    return EmployeeHistoryResponse(
        items=[
            EmployeeHistoryEvent(
                id=event.id,
                event_type=event.action,
                actor_name=actor_name,
                created_at=event.created_at,
                details=event.details,
            )
            for event, actor_name in rows
        ]
    )


def employee_options(session: Session, principal: Principal) -> EmployeeOptions:
    tenant_id = principal.tenant.id
    allowed_ids = allowed_location_ids(
        session,
        tenant_id,
        principal.user.id,
        principal.membership.role_code,
    )
    locations_query = select(BusinessLocation).where(
        BusinessLocation.tenant_id == tenant_id,
        BusinessLocation.active.is_(True),
    )
    if allowed_ids is not None:
        locations_query = locations_query.where(BusinessLocation.id.in_(allowed_ids))

    employees_query = select(Employee).where(Employee.tenant_id == tenant_id)
    if allowed_ids is not None:
        employees_query = employees_query.where(
            or_(Employee.work_location_id.in_(allowed_ids), Employee.work_location_id.is_(None))
        )

    login_query = (
        select(UserAccount.id, UserAccount.name, TenantMembership.user_identifier)
        .join(TenantMembership, TenantMembership.user_id == UserAccount.id)
        .where(
            TenantMembership.tenant_id == tenant_id,
            TenantMembership.membership_status == "active",
            UserAccount.account_status == "active",
        )
    )
    if allowed_ids is not None:
        login_query = login_query.where(
            select(MembershipLocation.user_id)
            .where(
                MembershipLocation.tenant_id == tenant_id,
                MembershipLocation.location_id.in_(allowed_ids),
                MembershipLocation.user_id == TenantMembership.user_id,
            )
            .exists(),
            ~select(MembershipLocation.user_id)
            .where(
                MembershipLocation.tenant_id == tenant_id,
                MembershipLocation.location_id.not_in(allowed_ids),
                MembershipLocation.user_id == TenantMembership.user_id,
            )
            .exists(),
        )
    login_rows = session.execute(login_query.order_by(UserAccount.name, UserAccount.id))
    return EmployeeOptions(
        locations=[
            EmployeeReference(id=row.id, name=row.name)
            for row in session.scalars(locations_query.order_by(BusinessLocation.name))
        ],
        departments=[
            EmployeeReference(id=row.id, name=row.name)
            for row in session.scalars(
                select(HRDepartment)
                .where(HRDepartment.tenant_id == tenant_id)
                .order_by(HRDepartment.name)
            )
        ],
        designations=[
            EmployeeReference(id=row.id, name=row.name)
            for row in session.scalars(
                select(HRDesignation)
                .where(HRDesignation.tenant_id == tenant_id)
                .order_by(HRDesignation.name)
            )
        ],
        reports_to=[
            EmployeeReference(id=row.id, name=row.full_name)
            for row in session.scalars(employees_query.order_by(Employee.full_name))
        ],
        logins=[
            EmployeeLoginReference(
                id=row.id,
                name=row.name,
                user_identifier=row.user_identifier,
            )
            for row in login_rows
        ],
    )
