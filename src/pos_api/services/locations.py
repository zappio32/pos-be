from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from pos_api.db.models import BusinessLocation
from pos_api.schemas.locations import LocationCreate, LocationUpdate


def list_locations(
    session: Session,
    tenant_id: UUID,
    allowed_ids: set[UUID] | None,
    *,
    include_inactive: bool = False,
) -> list[BusinessLocation]:
    statement = select(BusinessLocation).where(BusinessLocation.tenant_id == tenant_id)
    if not include_inactive:
        statement = statement.where(BusinessLocation.active.is_(True))
    if allowed_ids is not None:
        statement = statement.where(BusinessLocation.id.in_(allowed_ids))
    return list(session.scalars(statement.order_by(BusinessLocation.name, BusinessLocation.id)))


def _ensure_code_available(
    session: Session,
    tenant_id: UUID,
    code: str | None,
    *,
    exclude_location_id: UUID | None = None,
) -> None:
    if code is None:
        return
    statement = select(BusinessLocation.id).where(
        BusinessLocation.tenant_id == tenant_id,
        func.lower(func.trim(BusinessLocation.code)) == code.lower().strip(),
    )
    if exclude_location_id is not None:
        statement = statement.where(BusinessLocation.id != exclude_location_id)
    if session.scalar(statement.limit(1)) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A location with this code already exists",
        )


def create_location(
    session: Session,
    tenant_id: UUID,
    body: LocationCreate,
) -> BusinessLocation:
    _ensure_code_available(session, tenant_id, body.code)
    location = BusinessLocation(
        tenant_id=tenant_id,
        name=body.name,
        code=body.code,
        name_ar=body.name_ar,
        contact_email=body.contact_email,
        contact_phone=body.contact_phone,
        address=body.address,
        address_ar=body.address_ar,
        emirate=body.emirate,
        location_type=body.location_type,
        active=body.active,
    )
    session.add(location)
    session.flush()
    return location


def update_location(
    session: Session,
    tenant_id: UUID,
    location_id: UUID,
    changes: LocationUpdate,
) -> BusinessLocation:
    location = session.scalar(
        select(BusinessLocation).where(
            BusinessLocation.id == location_id,
            BusinessLocation.tenant_id == tenant_id,
        )
    )
    if location is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Location not found")

    values = changes.model_dump(exclude_unset=True)
    if "code" in values:
        _ensure_code_available(
            session,
            tenant_id,
            values["code"],
            exclude_location_id=location_id,
        )
    for field, value in values.items():
        setattr(location, field, value)
    session.flush()
    return location
