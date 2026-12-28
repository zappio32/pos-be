from sqlalchemy.orm import Session

from pos_api.db.models import Tenant
from pos_api.schemas.company import CompanyProfileUpdate


def update_company_profile(
    session: Session,
    tenant: Tenant,
    changes: CompanyProfileUpdate,
) -> Tenant:
    for field, value in changes.model_dump(exclude_unset=True).items():
        setattr(tenant, field, value)
    session.flush()
    return tenant
