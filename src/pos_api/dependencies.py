import hmac
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from pos_api.config import Settings
from pos_api.db.models import (
    AuthSession,
    Tenant,
    TenantMembership,
    UserAccount,
)
from pos_api.db.session import get_db_session
from pos_api.services.audit import record_audit_event
from pos_api.services.identity import accessible_location
from pos_api.services.permissions import has_permission
from pos_api.services.security import digest_token, session_is_expired, utc_now


@dataclass(frozen=True)
class Principal:
    auth_session: AuthSession
    user: UserAccount
    membership: TenantMembership
    tenant: Tenant


def ensure_allowed_origin(request: Request) -> None:
    settings: Settings = request.app.state.settings
    origin = request.headers.get("origin")
    if origin is None or origin not in settings.cors_origins:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Request origin is not allowed",
        )


def get_current_principal(
    request: Request,
    session: Session = Depends(get_db_session),
) -> Principal:
    settings: Settings = request.app.state.settings
    raw_token = request.cookies.get(settings.session_cookie_name)
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )

    row = session.execute(
        select(AuthSession, UserAccount, TenantMembership, Tenant)
        .join(
            TenantMembership,
            (TenantMembership.tenant_id == AuthSession.tenant_id)
            & (TenantMembership.user_id == AuthSession.user_id),
        )
        .join(UserAccount, UserAccount.id == AuthSession.user_id)
        .join(Tenant, Tenant.id == AuthSession.tenant_id)
        .where(AuthSession.token_digest == digest_token(raw_token))
    ).one_or_none()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )

    auth_session, user, membership, tenant = row
    now = utc_now()
    if (
        auth_session.revoked_at is not None
        or user.account_status != "active"
        or membership.membership_status != "active"
        or membership.role_code is None
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )
    if session_is_expired(
        auth_session.last_activity_at,
        auth_session.absolute_expires_at,
        now,
        settings.session_idle_minutes,
    ):
        auth_session.revoked_at = now
        session.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )

    if auth_session.current_location_id is not None:
        location = accessible_location(
            session,
            membership.tenant_id,
            membership.user_id,
            membership.role_code,
            auth_session.current_location_id,
        )
        if location is None:
            auth_session.current_location_id = None

    auth_session.last_activity_at = now
    session.commit()
    return Principal(auth_session, user, membership, tenant)


def require_csrf(
    request: Request,
    principal: Principal = Depends(get_current_principal),
) -> Principal:
    settings: Settings = request.app.state.settings
    ensure_allowed_origin(request)
    supplied = request.headers.get("x-csrf-token")
    cookie_token = request.cookies.get(settings.csrf_cookie_name)
    if (
        not supplied
        or not cookie_token
        or not hmac.compare_digest(supplied, cookie_token)
        or not hmac.compare_digest(
            digest_token(supplied),
            principal.auth_session.csrf_token_digest,
        )
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF validation failed",
        )
    return principal


def require_permission(permission: str):
    def dependency(
        request: Request,
        principal: Principal = Depends(get_current_principal),
        session: Session = Depends(get_db_session),
    ) -> Principal:
        if not has_permission(principal.membership.role_code, permission):
            record_audit_event(
                session,
                request,
                action=f"access.{permission}",
                result="denied",
                tenant_id=principal.tenant.id,
                actor_user_id=principal.user.id,
                location_id=principal.auth_session.current_location_id,
            )
            session.commit()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permission",
            )
        return principal

    return dependency


users_read_required = require_permission("users.read")
users_manage_required = require_permission("users.manage")
roles_read_required = require_permission("roles.read")
audit_read_required = require_permission("audit.read")
company_read_required = require_permission("company.read")
company_manage_required = require_permission("company.manage")
locations_read_required = require_permission("locations.read")
locations_manage_required = require_permission("locations.manage")
products_read_required = require_permission("products.read")
products_manage_required = require_permission("products.manage")
suppliers_read_required = require_permission("suppliers.read")
suppliers_manage_required = require_permission("suppliers.manage")
purchases_read_required = require_permission("purchases.read")
purchases_create_required = require_permission("purchases.create")
purchases_update_required = require_permission("purchases.update")
purchases_approve_required = require_permission("purchases.approve")
purchases_cancel_required = require_permission("purchases.cancel")
sales_read_required = require_permission("sales.read")
sales_manage_required = require_permission("sales.manage")
sales_approve_required = require_permission("sales.approve")
sales_cancel_required = require_permission("sales.cancel")
accounting_read_required = require_permission("accounting.read")
accounting_manage_required = require_permission("accounting.manage")
accounting_post_required = require_permission("accounting.post")
accounting_cancel_required = require_permission("accounting.cancel")
employees_read_required = require_permission("employees.read")
employees_manage_required = require_permission("employees.manage")
