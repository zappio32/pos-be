from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from pos_api.db.session import get_db_session
from pos_api.dependencies import (
    Principal,
    company_manage_required,
    company_read_required,
    require_csrf,
)
from pos_api.schemas.company import CompanyProfile, CompanyProfileUpdate
from pos_api.services.audit import record_audit_event
from pos_api.services.company import update_company_profile

router = APIRouter(prefix="/api/v1/company", tags=["company"])


@router.get("", response_model=CompanyProfile)
def get_company_profile(
    principal: Principal = Depends(company_read_required),
) -> CompanyProfile:
    return CompanyProfile.model_validate(principal.tenant)


@router.patch("", response_model=CompanyProfile)
def patch_company_profile(
    body: CompanyProfileUpdate,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(company_manage_required),
    session: Session = Depends(get_db_session),
) -> CompanyProfile:
    tenant = update_company_profile(session, principal.tenant, body)
    record_audit_event(
        session,
        request,
        action="company.profile.update",
        result="success",
        tenant_id=tenant.id,
        actor_user_id=principal.user.id,
        location_id=principal.auth_session.current_location_id,
    )
    session.commit()
    session.refresh(tenant)
    return CompanyProfile.model_validate(tenant)
