import logging
import smtplib
from datetime import timedelta
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from pos_api.config import Settings
from pos_api.db.models import (
    IdentityToken,
    MembershipLocation,
    SystemRole,
    TenantMembership,
    UserAccount,
)
from pos_api.db.session import get_db_session
from pos_api.dependencies import (
    Principal,
    require_csrf,
    users_manage_required,
    users_read_required,
)
from pos_api.schemas.identity import (
    UserCreate,
    UserListResponse,
    UserSummary,
    UserUpdate,
)
from pos_api.services.audit import record_audit_event
from pos_api.services.email import EmailDeliveryUnavailable, send_identity_link
from pos_api.services.identity import (
    ROLE_NAMES,
    allowed_location_ids,
    ensure_locations_belong_to_tenant,
    ensure_locations_within_actor_scope,
    ensure_role_exists,
    memberships_locations,
    replace_membership_locations,
    revoke_user_sessions,
    user_summaries,
    user_summary,
)
from pos_api.services.permissions import may_assign_role
from pos_api.services.security import digest_token, new_token, utc_now

router = APIRouter(prefix="/api/v1", tags=["users"])
logger = logging.getLogger(__name__)


def _send_invite(
    settings: Settings,
    email: str,
    token: str,
    *,
    reset: bool = False,
) -> None:
    if not settings.app_public_url:
        raise EmailDeliveryUnavailable("Application URL is not configured for identity emails")
    page = "password-reset" if reset else "accept-invite"
    subject = "POS password reset" if reset else "POS account invitation"
    send_identity_link(
        settings,
        email,
        subject=subject,
        url=f"{settings.app_public_url.rstrip('/')}/{page}",
        one_time_code=token,
    )


def _get_tenant_membership(
    session: Session,
    tenant_id: UUID,
    user_id: UUID,
) -> tuple[TenantMembership, UserAccount, str | None]:
    row = session.execute(
        select(TenantMembership, UserAccount, SystemRole.name)
        .join(UserAccount, UserAccount.id == TenantMembership.user_id)
        .outerjoin(SystemRole, SystemRole.code == TenantMembership.role_code)
        .where(
            TenantMembership.tenant_id == tenant_id,
            TenantMembership.user_id == user_id,
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return row[0], row[1], row[2]


@router.get("/users", response_model=UserListResponse)
def list_users(
    principal: Principal = Depends(users_read_required),
    session: Session = Depends(get_db_session),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    search: str | None = Query(default=None, max_length=100),
    membership_status: str | None = Query(default=None, pattern="^(invited|active|disabled)$"),
    role_code: str | None = Query(default=None, max_length=40),
    location_id: UUID | None = None,
) -> UserListResponse:
    visible_location_ids = allowed_location_ids(
        session,
        principal.tenant.id,
        principal.user.id,
        principal.membership.role_code,
    )
    conditions = [TenantMembership.tenant_id == principal.tenant.id]
    if visible_location_ids is not None:
        conditions.append(
            select(MembershipLocation.user_id)
            .where(
                MembershipLocation.tenant_id == principal.tenant.id,
                MembershipLocation.location_id.in_(visible_location_ids),
                MembershipLocation.user_id == TenantMembership.user_id,
            )
            .exists()
        )
        conditions.append(
            ~select(MembershipLocation.user_id)
            .where(
                MembershipLocation.tenant_id == principal.tenant.id,
                MembershipLocation.location_id.not_in(visible_location_ids),
                MembershipLocation.user_id == TenantMembership.user_id,
            )
            .exists()
        )
    if search:
        term = f"%{search.strip()}%"
        conditions.append(
            or_(
                UserAccount.name.ilike(term),
                UserAccount.email.ilike(term),
                TenantMembership.user_identifier.ilike(term),
            )
        )
    if membership_status:
        conditions.append(TenantMembership.membership_status == membership_status)
    if role_code:
        conditions.append(TenantMembership.role_code == role_code)
    if location_id:
        if visible_location_ids is not None and location_id not in visible_location_ids:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Location not found")
        conditions.append(
            select(MembershipLocation.user_id)
            .where(
                MembershipLocation.tenant_id == principal.tenant.id,
                MembershipLocation.location_id == location_id,
                MembershipLocation.user_id == TenantMembership.user_id,
            )
            .exists()
        )

    total = (
        session.scalar(
            select(func.count())
            .select_from(TenantMembership)
            .join(UserAccount, UserAccount.id == TenantMembership.user_id)
            .where(*conditions)
        )
        or 0
    )
    result_rows = list(
        session.execute(
            select(TenantMembership, UserAccount, SystemRole.name)
            .join(UserAccount, UserAccount.id == TenantMembership.user_id)
            .outerjoin(SystemRole, SystemRole.code == TenantMembership.role_code)
            .where(*conditions)
            .order_by(UserAccount.name, UserAccount.id)
            .offset(offset)
            .limit(limit)
        )
    )
    rows = [(row[0], row[1], row[2]) for row in result_rows]
    return UserListResponse(
        items=user_summaries(session, rows, visible_location_ids),
        offset=offset,
        limit=limit,
        total=total,
    )


@router.post("/users", response_model=UserSummary, status_code=status.HTTP_201_CREATED)
def create_user(
    body: UserCreate,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(users_manage_required),
    session: Session = Depends(get_db_session),
) -> UserSummary:
    settings: Settings = request.app.state.settings
    ensure_role_exists(body.role_code)
    if not may_assign_role(principal.membership.role_code, body.role_code):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Role assignment denied")
    locations = ensure_locations_belong_to_tenant(
        session,
        principal.tenant.id,
        body.location_ids,
    )
    ensure_locations_within_actor_scope(
        body.location_ids,
        allowed_location_ids(
            session,
            principal.tenant.id,
            principal.user.id,
            principal.membership.role_code,
        ),
    )

    email = str(body.email).strip().lower()
    matching_accounts = list(
        session.scalars(select(UserAccount).where(func.lower(UserAccount.email) == email))
    )
    if len(matching_accounts) > 1:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This email is associated with multiple global identities",
        )
    user = (
        matching_accounts[0]
        if matching_accounts
        else UserAccount(
            id=uuid4(),
            name=body.name.strip(),
            email=email,
            account_status="pending",
        )
    )
    if user.account_status == "disabled":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Account is disabled")
    if (
        session.get(
            TenantMembership,
            (principal.tenant.id, user.id),
        )
        is not None
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This identity is already a member of the tenant",
        )

    now = utc_now()
    token_value = new_token()
    membership = TenantMembership(
        tenant_id=principal.tenant.id,
        user_id=user.id,
        user_identifier=body.user_identifier.strip().lower(),
        role_code=body.role_code,
        membership_status="invited",
    )
    token = IdentityToken(
        tenant_id=principal.tenant.id,
        user_id=user.id,
        purpose="invite",
        token_digest=digest_token(token_value),
        expires_at=now + timedelta(hours=24),
    )
    try:
        if not matching_accounts:
            session.add(user)
            session.flush()
        session.add(membership)
        session.flush()
        session.add(token)
        session.flush()
        _send_invite(settings, email, token_value)
        session.add_all(
            MembershipLocation(
                tenant_id=principal.tenant.id,
                user_id=user.id,
                location_id=location.id,
            )
            for location in locations
        )
        record_audit_event(
            session,
            request,
            action="user.invite",
            result="success",
            tenant_id=principal.tenant.id,
            actor_user_id=principal.user.id,
            target_user_id=user.id,
        )
        session.commit()
    except (EmailDeliveryUnavailable, smtplib.SMTPException, OSError) as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Invitation email could not be delivered",
        ) from exc
    except IntegrityError as exc:
        session.rollback()
        logger.warning(
            "User invitation conflicted with an identity constraint",
            extra={
                "event": "identity.user_invite.conflict",
                "error_type": type(exc.orig).__name__,
            },
        )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A user identifier or membership already exists",
        ) from exc

    return user_summary(
        session,
        membership,
        user,
        ROLE_NAMES[body.role_code],
        allowed_location_ids(
            session,
            principal.tenant.id,
            principal.user.id,
            principal.membership.role_code,
        ),
    )


@router.patch("/users/{user_id}", response_model=UserSummary)
def update_user(
    user_id: UUID,
    body: UserUpdate,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(users_manage_required),
    session: Session = Depends(get_db_session),
) -> UserSummary:
    changes = body.model_fields_set
    if not changes:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="At least one field must be provided",
        )
    if user_id == principal.user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Users cannot modify their own access",
        )

    membership, user, role_name = _get_tenant_membership(
        session,
        principal.tenant.id,
        user_id,
    )
    if principal.membership.role_code != "owner" and membership.role_code == "owner":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User update denied")

    visible_location_ids = allowed_location_ids(
        session,
        principal.tenant.id,
        principal.user.id,
        principal.membership.role_code,
    )
    if visible_location_ids is not None:
        target_location_ids = {
            location.id
            for location in memberships_locations(
                session,
                principal.tenant.id,
                user.id,
            )
        }
        if not target_location_ids or not target_location_ids.issubset(visible_location_ids):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    access_changed = False
    if "name" in changes or "email" in changes:
        tenant_membership_count = (
            session.scalar(
                select(func.count())
                .select_from(TenantMembership)
                .where(TenantMembership.user_id == user.id)
            )
            or 0
        )
        if tenant_membership_count > 1:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A shared global identity cannot be edited from one tenant",
            )
        if "name" in changes and body.name is not None:
            user.name = body.name.strip()
        if "email" in changes and body.email is not None:
            normalized_email = str(body.email).strip().lower()
            conflicting_identity = session.scalar(
                select(UserAccount.id).where(
                    func.lower(UserAccount.email) == normalized_email,
                    UserAccount.id != user.id,
                )
            )
            if conflicting_identity is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Email is already associated with another identity",
                )
            user.email = normalized_email

    if "user_identifier" in changes:
        if body.user_identifier is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="User ID is required",
            )
        normalized_identifier = body.user_identifier.strip().lower()
        if membership.user_identifier != normalized_identifier:
            membership.user_identifier = normalized_identifier
            access_changed = True

    if "role_code" in changes:
        if body.role_code is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Role is required"
            )
        ensure_role_exists(body.role_code)
        if not may_assign_role(principal.membership.role_code, body.role_code):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="Role assignment denied"
            )
        if body.role_code != membership.role_code:
            if user_id == principal.user.id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN, detail="Self-escalation denied"
                )
            membership.role_code = body.role_code
            role_name = ROLE_NAMES[body.role_code]
            access_changed = True

    if "membership_status" in changes:
        if body.membership_status is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Membership status is required",
            )
        if body.membership_status == "active" and user.account_status != "active":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An identity must accept its invitation before activation",
            )
        if membership.membership_status != body.membership_status:
            membership.membership_status = body.membership_status
            access_changed = True

    if "location_ids" in changes:
        if body.location_ids is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Location assignments are required",
            )
        requested = set(body.location_ids)
        ensure_locations_belong_to_tenant(session, principal.tenant.id, body.location_ids)
        ensure_locations_within_actor_scope(body.location_ids, visible_location_ids)
        current = {
            location.id
            for location in memberships_locations(
                session,
                principal.tenant.id,
                user.id,
                active_only=False,
            )
        }
        if requested != current:
            replace_membership_locations(
                session,
                principal.tenant.id,
                user.id,
                body.location_ids,
            )
            access_changed = True

    now = utc_now()
    if access_changed:
        revoke_user_sessions(session, user.id, now)
    record_audit_event(
        session,
        request,
        action="user.update",
        result="success",
        tenant_id=principal.tenant.id,
        actor_user_id=principal.user.id,
        target_user_id=user.id,
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The user identifier or email conflicts with an existing identity",
        ) from exc

    return user_summary(
        session,
        membership,
        user,
        role_name,
        visible_location_ids,
    )


@router.post("/users/{user_id}/resend-invite", status_code=status.HTTP_204_NO_CONTENT)
def resend_invite(
    user_id: UUID,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(users_manage_required),
    session: Session = Depends(get_db_session),
) -> None:
    settings: Settings = request.app.state.settings
    membership, user, _ = _get_tenant_membership(session, principal.tenant.id, user_id)
    if membership.membership_status != "invited" or not user.email:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="User has no active invite"
        )
    if principal.membership.role_code != "owner" and membership.role_code == "owner":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invite action denied")

    now = utc_now()
    token_value = new_token()
    session.execute(
        update(IdentityToken)
        .where(
            IdentityToken.tenant_id == principal.tenant.id,
            IdentityToken.user_id == user.id,
            IdentityToken.purpose == "invite",
            IdentityToken.consumed_at.is_(None),
        )
        .values(consumed_at=now)
    )
    token = IdentityToken(
        tenant_id=principal.tenant.id,
        user_id=user.id,
        purpose="invite",
        token_digest=digest_token(token_value),
        expires_at=now + timedelta(hours=24),
    )
    session.add(token)
    session.flush()
    try:
        _send_invite(settings, user.email, token_value)
    except (EmailDeliveryUnavailable, smtplib.SMTPException, OSError) as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Invitation email could not be delivered",
        ) from exc
    record_audit_event(
        session,
        request,
        action="user.invite.resend",
        result="success",
        tenant_id=principal.tenant.id,
        actor_user_id=principal.user.id,
        target_user_id=user.id,
    )
    session.commit()


@router.post("/users/{user_id}/password-reset", status_code=status.HTTP_204_NO_CONTENT)
def send_password_reset(
    user_id: UUID,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(users_manage_required),
    session: Session = Depends(get_db_session),
) -> None:
    settings: Settings = request.app.state.settings
    membership, user, _ = _get_tenant_membership(session, principal.tenant.id, user_id)
    if principal.membership.role_code != "owner" and membership.role_code == "owner":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Reset action denied")
    if (
        membership.membership_status != "active"
        or user.account_status != "active"
        or not user.email
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Password reset is unavailable"
        )
    membership_count = (
        session.scalar(
            select(func.count())
            .select_from(TenantMembership)
            .where(TenantMembership.user_id == user.id)
        )
        or 0
    )
    if membership_count > 1:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A shared global identity cannot be reset from one tenant",
        )

    now = utc_now()
    token_value = new_token()
    session.execute(
        update(IdentityToken)
        .where(
            IdentityToken.user_id == user.id,
            IdentityToken.purpose == "password_reset",
            IdentityToken.consumed_at.is_(None),
        )
        .values(consumed_at=now)
    )
    token = IdentityToken(
        tenant_id=principal.tenant.id,
        user_id=user.id,
        purpose="password_reset",
        token_digest=digest_token(token_value),
        expires_at=now + timedelta(minutes=30),
    )
    session.add(token)
    session.flush()
    try:
        _send_invite(settings, user.email, token_value, reset=True)
    except (EmailDeliveryUnavailable, smtplib.SMTPException, OSError) as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Password reset email could not be delivered",
        ) from exc
    record_audit_event(
        session,
        request,
        action="user.password_reset.request",
        result="success",
        tenant_id=principal.tenant.id,
        actor_user_id=principal.user.id,
        target_user_id=user.id,
    )
    session.commit()
