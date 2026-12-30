from collections import Counter
from datetime import date
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from pos_api.db.models import (
    Employee,
    HRApplication,
    HRAppraisal,
    HRAttendance,
    HRCandidate,
    HREmployeeContract,
    HREmployeeDocument,
    HREmployeeInsurance,
    HRImprovementPlan,
    HRKpi,
    HRKpiUpdate,
    HRObjective,
    HROffer,
    HRProProcess,
    HRRequisition,
)
from pos_api.dependencies import Principal
from pos_api.schemas.hr_analytics import (
    HRAnalyticsBreakdown,
    HRAnalyticsCategory,
    HRAnalyticsKpi,
    HRAnalyticsResponse,
    HRAnalyticsRow,
)
from pos_api.services.identity import allowed_location_ids


def _validate_period(from_date: date, to_date: date) -> None:
    if from_date > to_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="From date must not be after to date",
        )


def _employee_conditions(principal: Principal, session: Session) -> list[object]:
    conditions: list[object] = [Employee.tenant_id == principal.tenant.id]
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
    return conditions


def _employee_rows(session: Session, principal: Principal) -> list[Employee]:
    return list(session.scalars(select(Employee).where(*_employee_conditions(principal, session))))


def _source_conditions(model: type, principal: Principal, session: Session) -> list[object]:
    conditions: list[object] = [model.tenant_id == principal.tenant.id]
    allowed_ids = allowed_location_ids(
        session,
        principal.tenant.id,
        principal.user.id,
        principal.membership.role_code,
    )
    if allowed_ids is not None and hasattr(model, "employee_id"):
        conditions.append(
            model.employee_id.in_(
                select(Employee.id).where(
                    Employee.tenant_id == principal.tenant.id,
                    or_(
                        Employee.work_location_id.in_(allowed_ids),
                        Employee.work_location_id.is_(None),
                    ),
                )
            )
        )
    if allowed_ids is not None and hasattr(model, "location_id"):
        conditions.append(model.location_id.in_(allowed_ids))
    return conditions


def _count(session: Session, model: type, conditions: list[object]) -> int:
    return int(session.scalar(select(func.count()).select_from(model).where(*conditions)) or 0)


def _headcount(employees: list[Employee], from_date: date, to_date: date) -> HRAnalyticsResponse:
    active = [
        item
        for item in employees
        if item.status == "Active"
        and item.joining_date is not None
        and item.joining_date <= to_date
        and (item.leaving_date is None or item.leaving_date > to_date)
    ]
    joins = [
        item
        for item in employees
        if item.joining_date and from_date <= item.joining_date <= to_date
    ]
    left = [
        item
        for item in employees
        if item.leaving_date and from_date <= item.leaving_date <= to_date
    ]
    ages = [(to_date - item.date_of_birth).days // 365 for item in active if item.date_of_birth]
    services = [(to_date - item.joining_date).days / 365 for item in active if item.joining_date]
    genders = Counter(item.gender or "Not set" for item in active)
    return HRAnalyticsResponse(
        category="headcount",
        from_date=from_date,
        to_date=to_date,
        available=True,
        formula_status="partial",
        kpis=[
            HRAnalyticsKpi(label="Active headcount", value=len(active), formula_status="verified"),
            HRAnalyticsKpi(label="New hires", value=len(joins), formula_status="verified"),
            HRAnalyticsKpi(label="Left", value=len(left), formula_status="verified"),
            HRAnalyticsKpi(label="Attrition %", value=None, formula_status="pending"),
            HRAnalyticsKpi(
                label="Average age",
                value=round(sum(ages) / len(ages), 1) if ages else None,
                formula_status="verified",
            ),
            HRAnalyticsKpi(
                label="Average service (years)",
                value=round(sum(services) / len(services), 1) if services else None,
                formula_status="verified",
            ),
            HRAnalyticsKpi(label="Men", value=genders["Male"], formula_status="verified"),
            HRAnalyticsKpi(label="Women", value=genders["Female"], formula_status="verified"),
            HRAnalyticsKpi(
                label="Nationalities",
                value=len({item.nationality for item in active}),
                formula_status="verified",
            ),
        ],
        breakdowns=[
            HRAnalyticsBreakdown(label=label, value=value)
            for label, value in sorted(genders.items())
        ],
        message=(
            "Attrition percentage and MISBA-specific workforce breakdown "
            "formulas remain pending."
        ),
    )


def _movement(
    employees: list[Employee],
    from_date: date,
    to_date: date,
    offset: int,
    limit: int,
    sort: str,
    order: str,
) -> HRAnalyticsResponse:
    rows: list[HRAnalyticsRow] = []
    for item in employees:
        if item.joining_date and from_date <= item.joining_date <= to_date:
            rows.append(
                HRAnalyticsRow(
                    id=f"{item.id}:joined",
                    employee_id=item.id,
                    full_name=item.full_name,
                    event_date=item.joining_date,
                    event_type="Joined",
                    status=item.status,
                )
            )
        if item.leaving_date and from_date <= item.leaving_date <= to_date:
            rows.append(
                HRAnalyticsRow(
                    id=f"{item.id}:left",
                    employee_id=item.id,
                    full_name=item.full_name,
                    event_date=item.leaving_date,
                    event_type="Left",
                    reason=item.leaving_reason,
                    status=item.status,
                )
            )
    sort_key = {
        "date": lambda row: row.event_date or date.min,
        "type": lambda row: row.event_type or "",
        "number": lambda row: row.employee_number or "",
        "full_name": lambda row: row.full_name,
        "department": lambda row: row.department or "",
        "reason": lambda row: row.reason or "",
    }.get(sort, lambda row: row.event_date or date.min)
    rows.sort(key=sort_key, reverse=order == "desc")
    return HRAnalyticsResponse(
        category="movement",
        from_date=from_date,
        to_date=to_date,
        available=True,
        formula_status="partial",
        rows=rows[offset : offset + limit],
        offset=offset,
        limit=limit,
        total=len(rows),
    )


def _attrition(employees: list[Employee], from_date: date, to_date: date) -> HRAnalyticsResponse:
    left = [
        item
        for item in employees
        if item.leaving_date and from_date <= item.leaving_date <= to_date
    ]
    reasons = Counter(item.leaving_reason or "Not set" for item in left)
    return HRAnalyticsResponse(
        category="attrition",
        from_date=from_date,
        to_date=to_date,
        available=True,
        formula_status="partial",
        kpis=[
            HRAnalyticsKpi(label="Left", value=len(left), formula_status="verified"),
            HRAnalyticsKpi(label="Attrition %", value=None, formula_status="pending"),
            HRAnalyticsKpi(label="Average service (years)", value=None, formula_status="pending"),
            HRAnalyticsKpi(label="Left within a year", value=None, formula_status="pending"),
            HRAnalyticsKpi(label="Leaving (open)", value=0, formula_status="pending"),
        ],
        breakdowns=[
            HRAnalyticsBreakdown(label=label, value=value)
            for label, value in sorted(reasons.items())
        ],
        message="Attrition percentages and tenure metrics require confirmed MISBA formulas.",
    )


def _nationality(
    employees: list[Employee], to_date: date, offset: int, limit: int, sort: str, order: str
) -> HRAnalyticsResponse:
    active = [
        item
        for item in employees
        if item.status == "Active"
        and item.joining_date
        and item.joining_date <= to_date
        and (item.leaving_date is None or item.leaving_date > to_date)
    ]
    counts = Counter(item.nationality or "Not set" for item in active)
    rows = [
        HRAnalyticsRow(
            id=f"nationality:{label}",
            full_name=label,
            nationality=label,
            details={"employees": value},
        )
        for label, value in counts.items()
    ]
    rows.sort(
        key=(lambda row: row.full_name)
        if sort == "nationality"
        else (lambda row: row.details["employees"] if row.details else 0),
        reverse=order == "desc",
    )
    return HRAnalyticsResponse(
        category="nationality",
        from_date=to_date,
        to_date=to_date,
        available=True,
        formula_status="partial",
        rows=rows[offset : offset + limit],
        offset=offset,
        limit=limit,
        total=len(rows),
    )


def _recruitment(
    session: Session, principal: Principal, from_date: date, to_date: date, source: str | None
) -> HRAnalyticsResponse:
    app_conditions = _source_conditions(HRApplication, principal, session)
    app_conditions.append(HRApplication.applied_at.between(from_date, to_date))
    query = select(HRApplication).where(*app_conditions)
    if source:
        query = query.join(HRCandidate).where(HRCandidate.source_id == source)
    applications = list(session.scalars(query))
    requisition_conditions = _source_conditions(HRRequisition, principal, session)
    requisition_conditions.append(HRRequisition.created_at.between(from_date, to_date))
    return HRAnalyticsResponse(
        category="recruitment",
        from_date=from_date,
        to_date=to_date,
        available=True,
        formula_status="partial",
        kpis=[
            HRAnalyticsKpi(
                label="Open requisitions",
                value=_count(
                    session,
                    HRRequisition,
                    requisition_conditions + [HRRequisition.status == "Open"],
                ),
                formula_status="verified",
            ),
            HRAnalyticsKpi(
                label="Candidates",
                value=len({row.candidate_id for row in applications}),
                formula_status="verified",
            ),
            HRAnalyticsKpi(
                label="Applications", value=len(applications), formula_status="verified"
            ),
            HRAnalyticsKpi(
                label="Offers made",
                value=_count(session, HROffer, [HROffer.tenant_id == principal.tenant.id]),
                formula_status="verified",
            ),
            HRAnalyticsKpi(
                label="Hired",
                value=sum(row.status == "Hired" for row in applications),
                formula_status="verified",
            ),
        ],
        rows=[
            HRAnalyticsRow(
                id=str(row.id),
                employee_id=row.candidate_id,
                full_name=str(row.candidate_id),
                event_date=row.applied_at,
                event_type=row.status,
            )
            for row in applications
        ],
        total=len(applications),
        message="Recruitment counts are New-POS-defined from stored requisitions and applications.",
    )


def _appraisal_analytics(
    session: Session, principal: Principal, from_date: date, to_date: date
) -> HRAnalyticsResponse:
    conditions = _source_conditions(HRAppraisal, principal, session)
    conditions.append(HRAppraisal.reviewed_at.between(from_date, to_date))
    rows = list(session.scalars(select(HRAppraisal).where(*conditions)))
    return HRAnalyticsResponse(
        category="appraisals",
        from_date=from_date,
        to_date=to_date,
        available=True,
        formula_status="partial",
        kpis=[
            HRAnalyticsKpi(label="Appraisals", value=len(rows), formula_status="verified"),
            HRAnalyticsKpi(
                label="Submitted",
                value=sum(row.status == "Submitted" for row in rows),
                formula_status="verified",
            ),
            HRAnalyticsKpi(
                label="Approved",
                value=sum(row.status == "Approved" for row in rows),
                formula_status="verified",
            ),
        ],
        rows=[
            HRAnalyticsRow(
                id=str(row.id),
                employee_id=row.employee_id,
                full_name=str(row.employee_id),
                event_date=row.reviewed_at.date() if row.reviewed_at else None,
                event_type=row.status,
            )
            for row in rows
        ],
        total=len(rows),
        message="Counts use stored statuses; rating formulas remain unverified.",
    )


def _kpi_setup(
    session: Session, principal: Principal, designation_id: UUID | None
) -> HRAnalyticsResponse:
    conditions = _source_conditions(HRKpi, principal, session)
    if designation_id:
        conditions.append(HRKpi.designation_id == designation_id)
    rows = list(session.scalars(select(HRKpi).where(*conditions)))
    return HRAnalyticsResponse(
        category="kpi-setup",
        from_date=date.today(),
        to_date=date.today(),
        available=True,
        formula_status="partial",
        kpis=[
            HRAnalyticsKpi(label="KPIs configured", value=len(rows), formula_status="verified"),
            HRAnalyticsKpi(
                label="Active", value=sum(row.active for row in rows), formula_status="verified"
            ),
            HRAnalyticsKpi(
                label="Inactive",
                value=sum(not row.active for row in rows),
                formula_status="verified",
            ),
        ],
        rows=[
            HRAnalyticsRow(
                id=str(row.id), full_name=row.name, status="Active" if row.active else "Inactive"
            )
            for row in rows
        ],
        total=len(rows),
    )


def _performance(
    session: Session, principal: Principal, from_date: date, to_date: date
) -> HRAnalyticsResponse:
    objective_conditions = _source_conditions(HRObjective, principal, session)
    objective_conditions.extend(
        [HRObjective.starts_on <= to_date, HRObjective.ends_on >= from_date]
    )
    update_conditions = _source_conditions(HRKpiUpdate, principal, session)
    update_conditions.append(HRKpiUpdate.recorded_at.between(from_date, to_date))
    plan_conditions = _source_conditions(HRImprovementPlan, principal, session)
    plan_conditions.extend(
        [HRImprovementPlan.starts_on <= to_date, HRImprovementPlan.ends_on >= from_date]
    )
    return HRAnalyticsResponse(
        category="performance-lifecycle",
        from_date=from_date,
        to_date=to_date,
        available=True,
        formula_status="partial",
        kpis=[
            HRAnalyticsKpi(
                label="Objectives",
                value=_count(session, HRObjective, objective_conditions),
                formula_status="verified",
            ),
            HRAnalyticsKpi(
                label="KPI updates",
                value=_count(session, HRKpiUpdate, update_conditions),
                formula_status="verified",
            ),
            HRAnalyticsKpi(
                label="Improvement plans",
                value=_count(session, HRImprovementPlan, plan_conditions),
                formula_status="verified",
            ),
        ],
        message="Lifecycle counts use stored records; MISBA lifecycle formulas remain pending.",
    )


def _attendance(
    session: Session, principal: Principal, from_date: date, to_date: date
) -> HRAnalyticsResponse:
    conditions = _source_conditions(HRAttendance, principal, session)
    conditions.append(HRAttendance.attendance_date.between(from_date, to_date))
    rows = list(session.scalars(select(HRAttendance).where(*conditions)))
    return HRAnalyticsResponse(
        category="attendance-patterns",
        from_date=from_date,
        to_date=to_date,
        available=True,
        formula_status="partial",
        kpis=[
            HRAnalyticsKpi(label="Attendance records", value=len(rows), formula_status="verified"),
            HRAnalyticsKpi(
                label="Present",
                value=sum(row.status == "Present" for row in rows),
                formula_status="verified",
            ),
            HRAnalyticsKpi(
                label="Absent",
                value=sum(row.status == "Absent" for row in rows),
                formula_status="verified",
            ),
            HRAnalyticsKpi(
                label="Late", value=sum(row.late for row in rows), formula_status="verified"
            ),
        ],
        rows=[
            HRAnalyticsRow(
                id=str(row.id),
                employee_id=row.employee_id,
                full_name=str(row.employee_id),
                event_date=row.attendance_date,
                event_type=row.status,
            )
            for row in rows
        ],
        total=len(rows),
        message="Threshold patterns are not calculated; counts use stored fields.",
    )


def _documents(
    session: Session, principal: Principal, from_date: date, to_date: date
) -> HRAnalyticsResponse:
    conditions = _source_conditions(HREmployeeDocument, principal, session)
    conditions.append(HREmployeeDocument.expiry_date.between(from_date, to_date))
    rows = list(session.scalars(select(HREmployeeDocument).where(*conditions)))
    return HRAnalyticsResponse(
        category="documents",
        from_date=from_date,
        to_date=to_date,
        available=True,
        formula_status="verified",
        kpis=[
            HRAnalyticsKpi(label="Expiring documents", value=len(rows), formula_status="verified")
        ],
        rows=[
            HRAnalyticsRow(
                id=str(row.id),
                employee_id=row.employee_id,
                full_name=str(row.employee_id),
                event_date=row.expiry_date,
                event_type=row.document_type,
                status=row.status,
            )
            for row in rows
        ],
        total=len(rows),
    )


def _contracts(
    session: Session, principal: Principal, from_date: date, to_date: date
) -> HRAnalyticsResponse:
    conditions = _source_conditions(HREmployeeContract, principal, session)
    conditions.append(HREmployeeContract.end_date.between(from_date, to_date))
    rows = list(session.scalars(select(HREmployeeContract).where(*conditions)))
    return HRAnalyticsResponse(
        category="contracts",
        from_date=from_date,
        to_date=to_date,
        available=True,
        formula_status="verified",
        kpis=[HRAnalyticsKpi(label="Contracts ending", value=len(rows), formula_status="verified")],
        rows=[
            HRAnalyticsRow(
                id=str(row.id),
                employee_id=row.employee_id,
                full_name=str(row.employee_id),
                event_date=row.end_date,
                event_type=row.contract_type,
                status=row.status,
            )
            for row in rows
        ],
        total=len(rows),
    )


def _pro(
    session: Session, principal: Principal, from_date: date, to_date: date
) -> HRAnalyticsResponse:
    conditions = _source_conditions(HRProProcess, principal, session)
    conditions.append(HRProProcess.started_at.between(from_date, to_date))
    rows = list(session.scalars(select(HRProProcess).where(*conditions)))
    return HRAnalyticsResponse(
        category="pro",
        from_date=from_date,
        to_date=to_date,
        available=True,
        formula_status="verified",
        kpis=[
            HRAnalyticsKpi(label="PRO processes", value=len(rows), formula_status="verified"),
            HRAnalyticsKpi(
                label="Completed",
                value=sum(row.status == "Completed" for row in rows),
                formula_status="verified",
            ),
            HRAnalyticsKpi(
                label="Fees", value=float(sum(row.fees for row in rows)), formula_status="verified"
            ),
        ],
        rows=[
            HRAnalyticsRow(
                id=str(row.id),
                employee_id=row.employee_id,
                full_name=str(row.employee_id),
                event_date=row.started_at,
                event_type=row.status,
                details={"fees": str(row.fees)},
            )
            for row in rows
        ],
        total=len(rows),
    )


def _insurance(
    session: Session, principal: Principal, from_date: date, to_date: date
) -> HRAnalyticsResponse:
    conditions = _source_conditions(HREmployeeInsurance, principal, session)
    conditions.extend(
        [
            HREmployeeInsurance.coverage_end.is_(None)
            | (HREmployeeInsurance.coverage_end >= from_date),
            HREmployeeInsurance.coverage_start <= to_date,
        ]
    )
    rows = list(session.scalars(select(HREmployeeInsurance).where(*conditions)))
    return HRAnalyticsResponse(
        category="insurance",
        from_date=from_date,
        to_date=to_date,
        available=True,
        formula_status="verified",
        kpis=[
            HRAnalyticsKpi(label="Active enrollments", value=len(rows), formula_status="verified")
        ],
        rows=[
            HRAnalyticsRow(
                id=str(row.id),
                employee_id=row.employee_id,
                full_name=str(row.employee_id),
                event_date=row.coverage_end,
                event_type=row.status,
            )
            for row in rows
        ],
        total=len(rows),
    )


def get_hr_analytics(
    session: Session,
    principal: Principal,
    category: HRAnalyticsCategory,
    from_date: date,
    to_date: date,
    offset: int,
    limit: int,
    source: str | None,
    designation_id: UUID | None,
    sort: str,
    order: str,
) -> HRAnalyticsResponse:
    _validate_period(from_date, to_date)
    employees = _employee_rows(session, principal)
    if category == "headcount":
        return _headcount(employees, from_date, to_date)
    if category == "movement":
        return _movement(employees, from_date, to_date, offset, limit, sort, order)
    if category == "attrition":
        return _attrition(employees, from_date, to_date)
    if category == "nationality":
        return _nationality(employees, to_date, offset, limit, sort, order)
    if category == "recruitment":
        return _recruitment(session, principal, from_date, to_date, source)
    if category == "appraisals":
        return _appraisal_analytics(session, principal, from_date, to_date)
    if category == "kpi-setup":
        return _kpi_setup(session, principal, designation_id)
    if category == "performance-lifecycle":
        return _performance(session, principal, from_date, to_date)
    if category == "attendance-patterns":
        return _attendance(session, principal, from_date, to_date)
    if category == "documents":
        return _documents(session, principal, from_date, to_date)
    if category == "contracts":
        return _contracts(session, principal, from_date, to_date)
    if category == "pro":
        return _pro(session, principal, from_date, to_date)
    if category == "insurance":
        return _insurance(session, principal, from_date, to_date)
    raise HTTPException(status_code=500, detail="Unsupported analytics category")
