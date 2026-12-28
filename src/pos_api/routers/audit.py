from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from pos_api.db.models import SecurityAuditEvent
from pos_api.db.session import get_db_session
from pos_api.dependencies import Principal, audit_read_required
from pos_api.schemas.identity import AuditEventListResponse, AuditEventSummary

router = APIRouter(prefix="/api/v1/audit-events", tags=["security audit"])


@router.get("", response_model=AuditEventListResponse)
def list_audit_events(
    principal: Principal = Depends(audit_read_required),
    session: Session = Depends(get_db_session),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
) -> AuditEventListResponse:
    scope = SecurityAuditEvent.tenant_id == principal.tenant.id
    total = session.scalar(select(func.count()).select_from(SecurityAuditEvent).where(scope)) or 0
    events = list(
        session.scalars(
            select(SecurityAuditEvent)
            .where(scope)
            .order_by(SecurityAuditEvent.created_at.desc(), SecurityAuditEvent.id)
            .offset(offset)
            .limit(limit)
        )
    )
    return AuditEventListResponse(
        items=[AuditEventSummary.model_validate(event) for event in events],
        offset=offset,
        limit=limit,
        total=total,
    )
