from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from pos_api.db.models import BUILT_IN_ROLES, SystemRole
from pos_api.db.session import get_db_session
from pos_api.dependencies import Principal, roles_read_required
from pos_api.schemas.identity import RoleSummary
from pos_api.services.permissions import role_permissions

router = APIRouter(prefix="/api/v1/roles", tags=["roles"])


@router.get("", response_model=list[RoleSummary])
def list_roles(
    _: Principal = Depends(roles_read_required),
    session: Session = Depends(get_db_session),
) -> list[RoleSummary]:
    roles = {
        role.code: role.name for role in session.query(SystemRole).order_by(SystemRole.name).all()
    }
    return [
        RoleSummary(
            code=code,
            name=roles.get(code, display_name),
            permissions=role_permissions(code),
        )
        for code, display_name in BUILT_IN_ROLES
    ]
