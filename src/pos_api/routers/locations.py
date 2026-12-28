from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from pos_api.db.models import BusinessLocation
from pos_api.db.session import get_db_session
from pos_api.dependencies import (
    Principal,
    locations_manage_required,
    locations_read_required,
    require_csrf,
    users_manage_required,
)
from pos_api.schemas.identity import LocationSummary
from pos_api.schemas.locations import LocationCreate, LocationDetails, LocationUpdate
from pos_api.services.audit import record_audit_event
from pos_api.services.identity import allowed_location_ids
from pos_api.services.locations import create_location, list_locations, update_location

router = APIRouter(prefix="/api/v1/locations", tags=["locations"])


def _location_code_conflict(error: IntegrityError) -> bool:
    constraint_name = getattr(getattr(error.orig, "diag", None), "constraint_name", None)
    return constraint_name == "uq_business_location_tenant_code_ci" or (
        "uq_business_location_tenant_code_ci" in str(error.orig)
    )


def _location_summary(location: BusinessLocation) -> LocationSummary:
    return LocationSummary.model_validate(location)


def _location_details(location: BusinessLocation) -> LocationDetails:
    return LocationDetails.model_validate(location)


def _record_conflicting_write(
    session: Session,
    request: Request,
    principal: Principal,
) -> None:
    record_audit_event(
        session,
        request,
        action="location.write",
        result="conflict",
        tenant_id=principal.tenant.id,
        actor_user_id=principal.user.id,
        location_id=principal.auth_session.current_location_id,
    )
    session.commit()


@router.get("", response_model=list[LocationSummary])
def get_locations(
    principal: Principal = Depends(users_manage_required),
    session: Session = Depends(get_db_session),
) -> list[LocationSummary]:
    allowed_ids = allowed_location_ids(
        session,
        principal.tenant.id,
        principal.user.id,
        principal.membership.role_code,
    )
    locations = list_locations(
        session,
        principal.tenant.id,
        allowed_ids,
    )
    return [_location_summary(location) for location in locations]


@router.get("/manage", response_model=list[LocationDetails])
def get_managed_locations(
    principal: Principal = Depends(locations_read_required),
    session: Session = Depends(get_db_session),
) -> list[LocationDetails]:
    role_code = principal.membership.role_code
    include_inactive = role_code == "owner"
    allowed_ids = None
    if role_code == "store_manager":
        allowed_ids = allowed_location_ids(
            session,
            principal.tenant.id,
            principal.user.id,
            role_code,
        )
    locations = list_locations(
        session,
        principal.tenant.id,
        allowed_ids,
        include_inactive=include_inactive,
    )
    return [_location_details(location) for location in locations]


@router.post("", response_model=LocationDetails, status_code=status.HTTP_201_CREATED)
def post_location(
    body: LocationCreate,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(locations_manage_required),
    session: Session = Depends(get_db_session),
) -> LocationDetails:
    try:
        location = create_location(session, principal.tenant.id, body)
        record_audit_event(
            session,
            request,
            action="location.create",
            result="success",
            tenant_id=principal.tenant.id,
            actor_user_id=principal.user.id,
            location_id=location.id,
        )
        session.commit()
        session.refresh(location)
    except IntegrityError as error:
        session.rollback()
        if not _location_code_conflict(error):
            raise
        _record_conflicting_write(session, request, principal)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A location with this code already exists",
        ) from error
    return _location_details(location)


@router.patch("/{location_id}", response_model=LocationDetails)
def patch_location(
    location_id: UUID,
    body: LocationUpdate,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(locations_manage_required),
    session: Session = Depends(get_db_session),
) -> LocationDetails:
    try:
        location = update_location(session, principal.tenant.id, location_id, body)
        record_audit_event(
            session,
            request,
            action="location.update",
            result="success",
            tenant_id=principal.tenant.id,
            actor_user_id=principal.user.id,
            location_id=location.id,
        )
        session.commit()
        session.refresh(location)
    except IntegrityError as error:
        session.rollback()
        if not _location_code_conflict(error):
            raise
        _record_conflicting_write(session, request, principal)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A location with this code already exists",
        ) from error
    return _location_details(location)
