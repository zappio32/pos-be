
from datetime import timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from pos_api.config import Settings
from pos_api.db.models import (
    BUILT_IN_ROLES,
    AuthSession,
    IdentityToken,
    Tenant,
    TenantMembership,
    UserAccount,
)
from pos_api.db.session import get_db_session
from pos_api.dependencies import (
    Principal,
    ensure_allowed_origin,
    get_current_principal,
    require_csrf,
)
from pos_api.schemas.auth import (
    AcceptInviteRequest,
    LoginRequest,
    LoginResponse,
    ResetPasswordRequest,
    SelectLocationRequest,
    SessionLocation,
    SessionResponse,
)
from pos_api.services.audit import record_audit_event
from pos_api.services.identity import (
    accessible_location,
    accessible_locations,
    location_summaries,
    revoke_user_sessions,
)
from pos_api.services.permissions import role_permissions
from pos_api.services.security import (
    as_utc,
    digest_token,
    dummy_password_hash,
    hash_password,
    new_token,
    password_hasher,
    utc_now,
    verify_password,
)

router = APIRouter(prefix="/api/v1/auth", tags=["authentication"])
GENERIC_LOGIN_ERROR = "Invalid credentials"


def _set_auth_cookies(
    response: Response,
    settings: Settings,
    session_token: str,
    csrf_token: str,
) -> None:
    # Session cookie remains restricted to API endpoints.
    response.set_cookie(
        settings.session_cookie_name,
        session_token,
        max_age=settings.session_absolute_hours * 60 * 60,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="lax",
        path="/api/v1",
    )

    # Remove legacy CSRF cookie scoped to /api/v1.
    response.delete_cookie(
        settings.csrf_cookie_name,
        path="/api/v1",
        secure=settings.session_cookie_secure,
        httponly=False,
        samesite="lax",
    )

    # CSRF cookie must be readable by frontend JavaScript
    # running at the application root.
    response.set_cookie(
        settings.csrf_cookie_name,
        csrf_token,
        max_age=settings.session_absolute_hours * 60 * 60,
        httponly=False,
        secure=settings.session_cookie_secure,
        samesite="lax",
        path="/",
    )


def _clear_auth_cookies(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        settings.session_cookie_name,
        path="/api/v1",
        secure=settings.session_cookie_secure,
        httponly=True,
        samesite="lax",
    )

    # Remove the current root-scoped CSRF cookie.
    response.delete_cookie(
        settings.csrf_cookie_name,
        path="/",
        secure=settings.session_cookie_secure,
        httponly=False,
        samesite="lax",
    )

    # Also remove any legacy CSRF cookie.
    response.delete_cookie(
        settings.csrf_cookie_name,
        path="/api/v1",
        secure=settings.session_cookie_secure,
        httponly=False,
        samesite="lax",
    )


def _failed_login(
    session: Session,
    request: Request,
    tenant_id: UUID | None,
    membership: TenantMembership | None,
    *,
    now,
    settings: Settings,
    count_failure: bool = True,
) -> None:
    if membership is not None and count_failure:
        window_start = membership.login_failure_window_started_at
        if window_start is None or now - as_utc(window_start) >= timedelta(
            minutes=settings.login_failure_window_minutes
        ):
            membership.login_failure_count = 0
            membership.login_failure_window_started_at = now
        membership.login_failure_count += 1
        if membership.login_failure_count >= settings.login_failure_limit:
            membership.login_locked_until = now + timedelta(minutes=settings.login_lockout_minutes)

    record_audit_event(
        session,
        request,
        action="auth.login",
        result="failure",
        tenant_id=tenant_id,
        actor_user_id=membership.user_id if membership is not None else None,
    )
    session.commit()


def _consume_token(
    session: Session,
    raw_token: str,
    purpose: str,
    now,
) -> tuple[IdentityToken, UserAccount, TenantMembership]:
    row = session.execute(
        select(IdentityToken, UserAccount, TenantMembership)
        .join(
            TenantMembership,
            (TenantMembership.tenant_id == IdentityToken.tenant_id)
            & (TenantMembership.user_id == IdentityToken.user_id),
        )
        .join(UserAccount, UserAccount.id == IdentityToken.user_id)
        .where(
            IdentityToken.token_digest == digest_token(raw_token),
            IdentityToken.purpose == purpose,
            IdentityToken.consumed_at.is_(None),
            IdentityToken.expires_at > now,
        )
        .with_for_update()
    ).one_or_none()

    if row is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This one-time code is invalid or expired",
        )

    return row[0], row[1], row[2]


@router.post("/login", response_model=LoginResponse)
def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    session: Session = Depends(get_db_session),
) -> LoginResponse:
    ensure_allowed_origin(request)
    settings: Settings = request.app.state.settings
    now = utc_now()

    tenant_code = body.tenant_code.strip().lower()
    user_identifier = body.user_identifier.strip().lower()

    tenant = session.scalar(
        select(Tenant).where(func.lower(func.trim(Tenant.code)) == tenant_code)
    )

    membership: TenantMembership | None = None
    user: UserAccount | None = None

    if tenant is not None:
        row = session.execute(
            select(TenantMembership, UserAccount)
            .join(UserAccount, UserAccount.id == TenantMembership.user_id)
            .where(
                TenantMembership.tenant_id == tenant.id,
                func.lower(func.trim(TenantMembership.user_identifier)) == user_identifier,
            )
            .with_for_update(of=UserAccount)
        ).one_or_none()

        if row is not None:
            membership, user = row

    password = body.password.get_secret_value()

    if membership is None or user is None:
        verify_password(dummy_password_hash(), password)
        _failed_login(
            session,
            request,
            tenant.id if tenant else None,
            None,
            now=now,
            settings=settings,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=GENERIC_LOGIN_ERROR,
        )

    if membership.login_locked_until is not None and as_utc(
        membership.login_locked_until
    ) > now:
        _failed_login(
            session,
            request,
            tenant.id,
            membership,
            now=now,
            settings=settings,
            count_failure=False,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=GENERIC_LOGIN_ERROR,
        )

    verified = verify_password(user.password_hash, password)

    if (
        not verified
        or user.account_status != "active"
        or membership.membership_status != "active"
        or membership.role_code not in {code for code, _ in BUILT_IN_ROLES}
    ):
        _failed_login(
            session,
            request,
            tenant.id,
            membership,
            now=now,
            settings=settings,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=GENERIC_LOGIN_ERROR,
        )

    membership.login_failure_count = 0
    membership.login_failure_window_started_at = None
    membership.login_locked_until = None

    if user.password_hash is not None and password_hasher().check_needs_rehash(
        user.password_hash
    ):
        user.password_hash = hash_password(password)

    session.execute(
        update(AuthSession)
        .where(
            AuthSession.user_id == user.id,
            AuthSession.revoked_at.is_(None),
        )
        .values(revoked_at=now)
        .where(
            (AuthSession.last_activity_at <= now - timedelta(minutes=settings.session_idle_minutes))
            | (AuthSession.absolute_expires_at <= now)
        )
    )

    active_sessions = list(
        session.scalars(
            select(AuthSession)
            .where(
                AuthSession.user_id == user.id,
                AuthSession.revoked_at.is_(None),
                AuthSession.last_activity_at
                > now - timedelta(minutes=settings.session_idle_minutes),
                AuthSession.absolute_expires_at > now,
            )
            .order_by(AuthSession.created_at)
        )
    )

    if len(active_sessions) >= settings.session_max_per_identity:
        record_audit_event(
            session,
            request,
            action="auth.login",
            result="denied",
            tenant_id=tenant.id,
            actor_user_id=user.id,
        )
        session.commit()

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The active session limit has been reached",
        )

    raw_session_token = new_token()
    raw_csrf_token = new_token()

    auth_session = AuthSession(
        tenant_id=tenant.id,
        user_id=user.id,
        token_digest=digest_token(raw_session_token),
        csrf_token_digest=digest_token(raw_csrf_token),
        created_at=now,
        last_activity_at=now,
        absolute_expires_at=now + timedelta(hours=settings.session_absolute_hours),
    )

    session.add(auth_session)

    record_audit_event(
        session,
        request,
        action="auth.login",
        result="success",
        tenant_id=tenant.id,
        actor_user_id=user.id,
    )

    session.commit()

    _set_auth_cookies(
        response,
        settings,
        raw_session_token,
        raw_csrf_token,
    )

    return LoginResponse(
        user_id=str(user.id),
        name=user.name,
        tenant_id=str(tenant.id),
        tenant_name=tenant.name,
        role_code=membership.role_code,
    )


@router.get("/session", response_model=SessionResponse)
def get_session(
    principal: Principal = Depends(get_current_principal),
    session: Session = Depends(get_db_session),
) -> SessionResponse:
    locations = accessible_locations(
        session,
        principal.membership.tenant_id,
        principal.membership.user_id,
        principal.membership.role_code,
    )

    return SessionResponse(
        user_id=str(principal.user.id),
        name=principal.user.name,
        tenant_id=str(principal.tenant.id),
        tenant_name=principal.tenant.name,
        role_code=principal.membership.role_code or "",
        permissions=role_permissions(principal.membership.role_code or ""),
        current_location_id=(
            str(principal.auth_session.current_location_id)
            if principal.auth_session.current_location_id
            else None
        ),
        locations=[
            SessionLocation.model_validate(location.model_dump())
            for location in location_summaries(locations)
        ],
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    response: Response,
    principal: Principal = Depends(require_csrf),
    session: Session = Depends(get_db_session),
) -> None:
    now = utc_now()
    principal.auth_session.revoked_at = now

    record_audit_event(
        session,
        request,
        action="auth.logout",
        result="success",
        tenant_id=principal.tenant.id,
        actor_user_id=principal.user.id,
        location_id=principal.auth_session.current_location_id,
    )

    session.commit()
    _clear_auth_cookies(response, request.app.state.settings)


@router.post("/location", response_model=SessionResponse)
def select_location(
    body: SelectLocationRequest,
    request: Request,
    principal: Principal = Depends(require_csrf),
    session: Session = Depends(get_db_session),
) -> SessionResponse:
    location_id = body.location_id

    location = accessible_location(
        session,
        principal.membership.tenant_id,
        principal.membership.user_id,
        principal.membership.role_code,
        location_id,
    )

    if location is None:
        record_audit_event(
            session,
            request,
            action="auth.location.select",
            result="denied",
            tenant_id=principal.tenant.id,
            actor_user_id=principal.user.id,
        )
        session.commit()

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Location not found",
        )

    principal.auth_session.current_location_id = location.id

    record_audit_event(
        session,
        request,
        action="auth.location.select",
        result="success",
        tenant_id=principal.tenant.id,
        actor_user_id=principal.user.id,
        location_id=location.id,
    )

    session.commit()

    locations = accessible_locations(
        session,
        principal.membership.tenant_id,
        principal.membership.user_id,
        principal.membership.role_code,
    )

    return SessionResponse(
        user_id=str(principal.user.id),
        name=principal.user.name,
        tenant_id=str(principal.tenant.id),
        tenant_name=principal.tenant.name,
        role_code=principal.membership.role_code or "",
        permissions=role_permissions(principal.membership.role_code or ""),
        current_location_id=str(location.id),
        locations=[
            SessionLocation.model_validate(item.model_dump())
            for item in location_summaries(locations)
        ],
    )


@router.post("/invite/accept", status_code=status.HTTP_204_NO_CONTENT)
def accept_invite(
    body: AcceptInviteRequest,
    request: Request,
    session: Session = Depends(get_db_session),
) -> None:
    ensure_allowed_origin(request)

    now = utc_now()
    token, user, membership = _consume_token(
        session,
        body.token,
        "invite",
        now,
    )

    if user.account_status == "disabled" or membership.membership_status != "invited":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invite is not active",
        )

    if user.password_hash is None:
        if body.password is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="A new password is required",
            )

        user.password_hash = hash_password(body.password.get_secret_value())
        user.account_status = "active"

    elif user.account_status != "active":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Account is not active",
        )

    membership.membership_status = "active"
    token.consumed_at = now

    record_audit_event(
        session,
        request,
        action="identity.invite.accept",
        result="success",
        tenant_id=membership.tenant_id,
        actor_user_id=user.id,
    )

    session.commit()


@router.post("/password-reset/complete", status_code=status.HTTP_204_NO_CONTENT)
def complete_password_reset(
    body: ResetPasswordRequest,
    request: Request,
    session: Session = Depends(get_db_session),
) -> None:
    ensure_allowed_origin(request)

    now = utc_now()
    token, user, membership = _consume_token(
        session,
        body.token,
        "password_reset",
        now,
    )

    if user.account_status != "active" or membership.membership_status != "active":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Reset is not active",
        )

    user.password_hash = hash_password(body.password.get_secret_value())
    token.consumed_at = now

    revoke_user_sessions(session, user.id, now)

    session.execute(
        update(IdentityToken)
        .where(
            IdentityToken.user_id == user.id,
            IdentityToken.consumed_at.is_(None),
        )
        .values(consumed_at=now)
    )

    record_audit_event(
        session,
        request,
        action="identity.password.reset",
        result="success",
        tenant_id=membership.tenant_id,
        actor_user_id=user.id,
    )

    session.commit()
