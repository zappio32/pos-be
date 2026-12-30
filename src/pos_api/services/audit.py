from datetime import timedelta
from uuid import UUID

from fastapi import Request
from sqlalchemy import delete
from sqlalchemy.orm import Session

from pos_api.db.models import SecurityAuditEvent
from pos_api.services.security import utc_now


def record_audit_event(
    session: Session,
    request: Request,
    *,
    action: str,
    result: str,
    tenant_id: UUID | None = None,
    actor_user_id: UUID | None = None,
    target_user_id: UUID | None = None,
    target_employee_id: UUID | None = None,
    location_id: UUID | None = None,
    details: dict[str, object] | None = None,
) -> SecurityAuditEvent:
    client = request.client
    event = SecurityAuditEvent(
        actor_user_id=actor_user_id,
        target_user_id=target_user_id,
        target_employee_id=target_employee_id,
        tenant_id=tenant_id,
        location_id=location_id,
        action=action,
        result=result,
        request_id=request.state.request_id,
        source_ip=client.host if client is not None else None,
        details=details,
    )
    session.add(event)
    return event


def purge_expired_audit_events(session: Session) -> int:
    cutoff = utc_now() - timedelta(days=365)
    result = session.execute(
        delete(SecurityAuditEvent).where(SecurityAuditEvent.created_at < cutoff)
    )
    return result.rowcount or 0
