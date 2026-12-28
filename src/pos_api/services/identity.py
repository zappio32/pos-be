from datetime import datetime
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from pos_api.db.models import (
    BUILT_IN_ROLES,
    AuthSession,
    BusinessLocation,
    MembershipLocation,
    TenantMembership,
    UserAccount,
)
from pos_api.schemas.identity import LocationSummary, UserSummary

ROLE_NAMES = dict(BUILT_IN_ROLES)


def memberships_locations(
    session: Session,
    tenant_id: UUID,
    user_id: UUID,
    *,
    active_only: bool = True,
) -> list[BusinessLocation]:
    statement = (
        select(BusinessLocation)
        .join(
            MembershipLocation,
            (MembershipLocation.tenant_id == BusinessLocation.tenant_id)
            & (MembershipLocation.location_id == BusinessLocation.id),
        )
        .where(
            MembershipLocation.tenant_id == tenant_id,
            MembershipLocation.user_id == user_id,
        )
        .order_by(BusinessLocation.name, BusinessLocation.id)
    )
    if active_only:
        statement = statement.where(BusinessLocation.active.is_(True))
    return list(session.scalars(statement))


def accessible_locations(
    session: Session,
    tenant_id: UUID,
    user_id: UUID,
    role_code: str | None,
) -> list[BusinessLocation]:
    statement = select(BusinessLocation).where(
        BusinessLocation.tenant_id == tenant_id,
        BusinessLocation.active.is_(True),
    )
    if role_code != "owner":
        statement = statement.join(
            MembershipLocation,
            (MembershipLocation.tenant_id == BusinessLocation.tenant_id)
            & (MembershipLocation.location_id == BusinessLocation.id),
        ).where(
            MembershipLocation.tenant_id == tenant_id,
            MembershipLocation.user_id == user_id,
        )
    return list(session.scalars(statement.order_by(BusinessLocation.name, BusinessLocation.id)))


def accessible_location(
    session: Session,
    tenant_id: UUID,
    user_id: UUID,
    role_code: str | None,
    location_id: UUID,
) -> BusinessLocation | None:
    statement = select(BusinessLocation).where(
        BusinessLocation.tenant_id == tenant_id,
        BusinessLocation.id == location_id,
        BusinessLocation.active.is_(True),
    )
    if role_code != "owner":
        statement = statement.join(
            MembershipLocation,
            (MembershipLocation.tenant_id == BusinessLocation.tenant_id)
            & (MembershipLocation.location_id == BusinessLocation.id),
        ).where(
            MembershipLocation.tenant_id == tenant_id,
            MembershipLocation.user_id == user_id,
        )
    return session.scalar(statement)


def allowed_location_ids(
    session: Session,
    tenant_id: UUID,
    user_id: UUID,
    role_code: str | None,
) -> set[UUID] | None:
    if role_code == "owner":
        return None
    return {location.id for location in memberships_locations(session, tenant_id, user_id)}


def location_summaries(locations: list[BusinessLocation]) -> list[LocationSummary]:
    return [
        LocationSummary(
            id=location.id,
            name=location.name,
            code=location.code,
            location_type=location.location_type,
            active=location.active,
        )
        for location in locations
    ]


def ensure_role_exists(role_code: str) -> None:
    if role_code not in ROLE_NAMES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Unknown built-in role",
        )


def ensure_locations_belong_to_tenant(
    session: Session,
    tenant_id: UUID,
    location_ids: list[UUID],
) -> list[BusinessLocation]:
    if len(location_ids) != len(set(location_ids)):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Location assignments must not contain duplicates",
        )
    if not location_ids:
        return []
    locations = list(
        session.scalars(
            select(BusinessLocation).where(
                BusinessLocation.tenant_id == tenant_id,
                BusinessLocation.id.in_(location_ids),
                BusinessLocation.active.is_(True),
            )
        )
    )
    if {location.id for location in locations} != set(location_ids):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Every assigned location must be active and belong to this tenant",
        )
    return locations


def ensure_locations_within_actor_scope(
    location_ids: list[UUID],
    allowed_ids: set[UUID] | None,
) -> None:
    if allowed_ids is not None and (
        not location_ids or not set(location_ids).issubset(allowed_ids)
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Location assignment denied",
        )


def replace_membership_locations(
    session: Session,
    tenant_id: UUID,
    user_id: UUID,
    location_ids: list[UUID],
) -> None:
    ensure_locations_belong_to_tenant(session, tenant_id, location_ids)
    session.execute(
        delete(MembershipLocation).where(
            MembershipLocation.tenant_id == tenant_id,
            MembershipLocation.user_id == user_id,
        )
    )
    session.add_all(
        MembershipLocation(
            tenant_id=tenant_id,
            user_id=user_id,
            location_id=location_id,
        )
        for location_id in location_ids
    )


def user_summary(
    session: Session,
    membership: TenantMembership,
    user: UserAccount,
    role_name: str | None,
    visible_location_ids: set[UUID] | None = None,
) -> UserSummary:
    locations = memberships_locations(session, membership.tenant_id, membership.user_id)
    if visible_location_ids is not None:
        locations = [location for location in locations if location.id in visible_location_ids]
    return UserSummary(
        id=user.id,
        name=user.name,
        email=user.email,
        user_identifier=membership.user_identifier,
        role_code=membership.role_code,
        role_name=role_name,
        account_status=user.account_status,
        membership_status=membership.membership_status,
        locations=location_summaries(locations),
    )


def user_summaries(
    session: Session,
    rows: list[tuple[TenantMembership, UserAccount, str | None]],
    visible_location_ids: set[UUID] | None = None,
) -> list[UserSummary]:
    user_ids = [membership.user_id for membership, _, _ in rows]
    locations_by_user: dict[UUID, list[BusinessLocation]] = {user_id: [] for user_id in user_ids}
    if user_ids:
        location_rows = session.execute(
            select(MembershipLocation.user_id, BusinessLocation)
            .join(
                BusinessLocation,
                (BusinessLocation.tenant_id == MembershipLocation.tenant_id)
                & (BusinessLocation.id == MembershipLocation.location_id),
            )
            .where(
                MembershipLocation.tenant_id == rows[0][0].tenant_id,
                MembershipLocation.user_id.in_(user_ids),
                BusinessLocation.active.is_(True),
            )
            .order_by(BusinessLocation.name, BusinessLocation.id)
        )
        for user_id, location in location_rows:
            if visible_location_ids is None or location.id in visible_location_ids:
                locations_by_user[user_id].append(location)

    return [
        UserSummary(
            id=user.id,
            name=user.name,
            email=user.email,
            user_identifier=membership.user_identifier,
            role_code=membership.role_code,
            role_name=role_name,
            account_status=user.account_status,
            membership_status=membership.membership_status,
            locations=location_summaries(locations_by_user[membership.user_id]),
        )
        for membership, user, role_name in rows
    ]


def revoke_user_sessions(session: Session, user_id: UUID, now: datetime) -> None:
    session.execute(
        update(AuthSession)
        .where(
            AuthSession.user_id == user_id,
            AuthSession.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
