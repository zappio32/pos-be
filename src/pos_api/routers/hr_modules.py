from datetime import date
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from pos_api.db.models import (
    Employee,
    HRApplication,
    HRAppraisal,
    HRAppraisalCycle,
    HRAttendance,
    HRCandidate,
    HREmployeeContract,
    HREmployeeDocument,
    HREmployeeInsurance,
    HRImprovementPlan,
    HRInsurancePolicy,
    HRInsuranceProvider,
    HRKpi,
    HRKpiUpdate,
    HRObjective,
    HROffer,
    HRProChecklistTemplate,
    HRProProcess,
    HRProProcessStep,
    HRRecruitmentSource,
    HRRequisition,
)
from pos_api.db.session import get_db_session
from pos_api.dependencies import Principal, employees_manage_required, employees_read_required
from pos_api.services.identity import allowed_location_ids

router = APIRouter(prefix="/api/v1/hr", tags=["hr-modules"])


RESOURCE_MODELS: dict[str, type] = {
    "recruitment/sources": HRRecruitmentSource,
    "recruitment/requisitions": HRRequisition,
    "recruitment/candidates": HRCandidate,
    "recruitment/applications": HRApplication,
    "recruitment/offers": HROffer,
    "appraisals/cycles": HRAppraisalCycle,
    "appraisals/records": HRAppraisal,
    "kpi/library": HRKpi,
    "performance/objectives": HRObjective,
    "performance/kpi-updates": HRKpiUpdate,
    "performance/improvement-plans": HRImprovementPlan,
    "attendance": HRAttendance,
    "documents": HREmployeeDocument,
    "contracts": HREmployeeContract,
    "pro/templates": HRProChecklistTemplate,
    "pro/processes": HRProProcess,
    "pro/steps": HRProProcessStep,
    "insurance/providers": HRInsuranceProvider,
    "insurance/policies": HRInsurancePolicy,
    "insurance/enrollments": HREmployeeInsurance,
}

REQUIRED_FIELDS: dict[str, tuple[str, ...]] = {
    "recruitment/sources": ("name",),
    "recruitment/requisitions": ("title",),
    "recruitment/candidates": ("full_name",),
    "recruitment/applications": ("requisition_id", "candidate_id", "applied_at"),
    "recruitment/offers": ("application_id",),
    "appraisals/cycles": ("name", "starts_on", "ends_on"),
    "appraisals/records": ("cycle_id", "employee_id"),
    "kpi/library": ("name",),
    "performance/objectives": ("employee_id", "objective", "starts_on", "ends_on"),
    "performance/kpi-updates": ("employee_id", "kpi_id", "recorded_at", "value"),
    "performance/improvement-plans": ("employee_id", "plan", "starts_on", "ends_on"),
    "attendance": ("employee_id", "attendance_date", "status"),
    "documents": ("employee_id", "document_type"),
    "contracts": ("employee_id", "contract_type", "start_date"),
    "pro/templates": ("name", "process_type"),
    "pro/processes": ("employee_id", "template_id", "started_at"),
    "pro/steps": ("process_id", "name"),
    "insurance/providers": ("name",),
    "insurance/policies": ("provider_id", "name", "policy_type"),
    "insurance/enrollments": ("employee_id", "policy_id", "coverage_start"),
}

STATUS_TRANSITIONS: dict[str, dict[str, set[str]]] = {
    "recruitment/requisitions": {
        "Open": {"Filled", "Closed"},
        "Filled": {"Closed"},
        "Closed": set(),
    },
    "recruitment/applications": {
        "Applied": {"Screening", "Closed"},
        "Screening": {"Shortlisted", "Closed"},
        "Shortlisted": {"Interviewed", "Closed"},
        "Interviewed": {"Selected", "Closed"},
        "Selected": {"Offer letter approval", "Closed"},
        "Offer letter approval": {"Offer sent", "Closed"},
        "Offer sent": {"Move to onboarding", "Closed"},
        "Move to onboarding": {"Hired", "Closed"},
        "Hired": set(),
        "Closed": set(),
    },
    "recruitment/offers": {
        "Draft": {"Approval", "Sent"},
        "Approval": {"Sent", "Declined"},
        "Sent": {"Accepted", "Declined"},
        "Accepted": set(),
        "Declined": set(),
    },
    "appraisals/records": {
        "Draft": {"Submitted"},
        "Submitted": {"Approved", "Appealed"},
        "Approved": set(),
        "Appealed": {"Submitted"},
    },
    "performance/improvement-plans": {"Open": {"Closed"}, "Closed": set()},
    "pro/processes": {
        "Started": {"In progress", "Cancelled"},
        "In progress": {"Completed", "Cancelled"},
        "Completed": set(),
        "Cancelled": set(),
    },
}


def _model(resource: str) -> type:
    try:
        return RESOURCE_MODELS[resource]
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Unknown HR resource") from exc


def _payload(resource: str, values: dict[str, Any], *, create: bool) -> dict[str, Any]:
    model = _model(resource)
    allowed = set(model.__table__.columns.keys()) - {"id", "tenant_id", "created_at", "updated_at"}
    unknown = set(values) - allowed
    if unknown:
        raise HTTPException(
            status_code=422, detail=f"Unsupported fields: {', '.join(sorted(unknown))}"
        )
    if create:
        missing = [field for field in REQUIRED_FIELDS[resource] if not values.get(field)]
        if missing:
            raise HTTPException(
                status_code=422, detail=f"Missing required fields: {', '.join(missing)}"
            )
    for key, value in list(values.items()):
        column = model.__table__.columns[key]
        if value is None:
            continue
        try:
            python_type = column.type.python_type
            if python_type is date and isinstance(value, str):
                values[key] = date.fromisoformat(value)
            elif python_type is UUID and isinstance(value, str):
                values[key] = UUID(value)
            elif python_type is bool and isinstance(value, str):
                values[key] = value.lower() in {"true", "1", "yes"}
        except (NotImplementedError, TypeError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=f"Invalid value for {key}") from exc
    return values


def _validate_transition(resource: str, current: str | None, new: str | None) -> None:
    if new is None or current is None:
        return
    allowed = STATUS_TRANSITIONS.get(resource, {}).get(current)
    if allowed is not None and new not in allowed:
        raise HTTPException(status_code=409, detail=f"Cannot transition from {current} to {new}")


def _serialize(record: Any) -> dict[str, Any]:
    return {column.name: getattr(record, column.name) for column in record.__table__.columns}


def _record(resource: str, session: Session, tenant_id: UUID, record_id: UUID) -> Any:
    model = _model(resource)
    record = session.scalar(
        select(model).where(model.tenant_id == tenant_id, model.id == record_id)
    )
    if record is None:
        raise HTTPException(status_code=404, detail="HR record not found")
    return record


def _enforce_location_scope(
    resource: str,
    values: dict[str, Any],
    principal: Principal,
    session: Session,
) -> None:
    allowed_ids = allowed_location_ids(
        session,
        principal.tenant.id,
        principal.user.id,
        principal.membership.role_code,
    )
    if allowed_ids is None:
        return

    location_id = values.get("location_id")
    if location_id is not None and UUID(str(location_id)) not in allowed_ids:
        raise HTTPException(status_code=403, detail="Location is outside your assigned locations")

    employee_id = values.get("employee_id")
    if employee_id is not None:
        employee_location = session.scalar(
            select(Employee.work_location_id).where(
                Employee.tenant_id == principal.tenant.id,
                Employee.id == UUID(str(employee_id)),
            )
        )
        if employee_location is not None and employee_location not in allowed_ids:
            raise HTTPException(
                status_code=403,
                detail="Employee is outside your assigned locations",
            )

    requisition_id = values.get("requisition_id")
    if requisition_id is not None:
        requisition_location = session.scalar(
            select(HRRequisition.location_id).where(
                HRRequisition.tenant_id == principal.tenant.id,
                HRRequisition.id == UUID(str(requisition_id)),
            )
        )
        if requisition_location is not None and requisition_location not in allowed_ids:
            raise HTTPException(
                status_code=403,
                detail="Requisition is outside your assigned locations",
            )


def _register(resource: str) -> None:
    model = _model(resource)

    def list_records(
        principal: Principal = Depends(employees_read_required),
        session: Session = Depends(get_db_session),
        offset: int = Query(default=0, ge=0),
        limit: int = Query(default=50, ge=1, le=100),
    ) -> dict[str, Any]:
        conditions = [model.tenant_id == principal.tenant.id]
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
        rows = session.scalars(
            select(model)
            .where(*conditions)
            .order_by(model.created_at if hasattr(model, "created_at") else model.id)
            .offset(offset)
            .limit(limit)
        )
        items = [_serialize(row) for row in rows]
        return {"items": items, "offset": offset, "limit": limit, "total": len(items)}

    def create_record(
        payload: dict[str, Any],
        principal: Principal = Depends(employees_manage_required),
        session: Session = Depends(get_db_session),
    ) -> dict[str, Any]:
        values = _payload(resource, payload, create=True)
        _enforce_location_scope(resource, values, principal, session)
        record = model(tenant_id=principal.tenant.id, **values)
        session.add(record)
        session.commit()
        session.refresh(record)
        return _serialize(record)

    def update_record(
        record_id: UUID,
        payload: dict[str, Any],
        principal: Principal = Depends(employees_manage_required),
        session: Session = Depends(get_db_session),
    ) -> dict[str, Any]:
        record = _record(resource, session, principal.tenant.id, record_id)
        values = _payload(resource, payload, create=False)
        _enforce_location_scope(resource, values, principal, session)
        if "status" in values:
            _validate_transition(resource, getattr(record, "status", None), values["status"])
        for key, value in values.items():
            setattr(record, key, value)
        session.commit()
        session.refresh(record)
        return _serialize(record)

    def delete_record(
        record_id: UUID,
        principal: Principal = Depends(employees_manage_required),
        session: Session = Depends(get_db_session),
    ) -> None:
        record = _record(resource, session, principal.tenant.id, record_id)
        _enforce_location_scope(resource, _serialize(record), principal, session)
        session.delete(record)
        session.commit()

    path = f"/{resource}"
    router.add_api_route(path, list_records, methods=["GET"], response_model=dict)
    router.add_api_route(
        path, create_record, methods=["POST"], status_code=201, response_model=dict
    )
    router.add_api_route(
        f"{path}/{{record_id}}", update_record, methods=["PATCH"], response_model=dict
    )
    router.add_api_route(
        f"{path}/{{record_id}}", delete_record, methods=["DELETE"], status_code=204
    )


for resource_name in RESOURCE_MODELS:
    _register(resource_name)
