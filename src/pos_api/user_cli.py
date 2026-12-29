import argparse
import getpass
import re
import sys
from collections.abc import Sequence
from uuid import UUID

from fastapi import HTTPException
from pydantic import SecretStr, ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from pos_api.config import get_settings
from pos_api.db.engine import create_database_engine
from pos_api.db.models import (
    BUILT_IN_ROLES,
    BusinessLocation,
    MembershipLocation,
    SystemRole,
    Tenant,
    TenantMembership,
    UserAccount,
)
from pos_api.db.session import create_session_factory
from pos_api.schemas.auth import PasswordInput
from pos_api.schemas.identity import UserCreate
from pos_api.services.identity import (
    create_tenant_user_membership,
    ensure_user_identity_available,
)
from pos_api.services.permissions import may_assign_role
from pos_api.services.security import hash_password


def _role_code(value: str) -> str:
    normalized = value.strip().casefold()
    role_code = next(
        (
            code
            for code, name in BUILT_IN_ROLES
            if normalized in {code.casefold(), name.casefold()}
        ),
        None,
    )
    if role_code is None:
        raise ValueError("Role must match a built-in role name or code.")
    if role_code == "owner":
        raise ValueError("This command cannot create an Owner.")
    if not may_assign_role("owner", role_code):
        raise ValueError("The existing role policy does not allow assigning this role.")
    return role_code


def _arguments(argv: Sequence[str] | None = None) -> tuple[argparse.Namespace, UserCreate]:
    parser = argparse.ArgumentParser(
        description="Create a tenant user with an interactive password."
    )
    parser.add_argument("--tenant-code", required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--user-id", required=True)
    parser.add_argument("--email", required=True)
    parser.add_argument(
        "--role",
        required=True,
        help="Built-in role name or code; Owner is prohibited.",
    )
    args = parser.parse_args(argv)

    tenant_code = args.tenant_code.strip().lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,39}", tenant_code):
        parser.error("Tenant code must be 1-40 letters, digits, or hyphens.")
    try:
        user = UserCreate(
            name=args.name,
            user_identifier=args.user_id,
            email=args.email,
            role_code=_role_code(args.role),
        )
    except (ValidationError, ValueError) as exc:
        parser.error(str(exc))
    return args, user


def _choose_location_ids(locations: list[BusinessLocation]) -> list[UUID]:
    if not locations:
        raise ValueError(
            "No active tenant locations exist; a location-scoped user cannot be created."
        )

    print("Active locations for this tenant:")
    for index, location in enumerate(locations, start=1):
        code = f" [{location.code}]" if location.code else ""
        print(f"  {index}. {location.name}{code}")

    raw_selection = input("Select one or more location numbers, separated by commas: ")
    try:
        indexes = [int(value.strip()) for value in raw_selection.split(",") if value.strip()]
    except ValueError as exc:
        raise ValueError("Enter valid location numbers separated by commas.") from exc
    if not indexes or len(indexes) != len(set(indexes)):
        raise ValueError("Select one or more distinct active location numbers.")
    if any(index < 1 or index > len(locations) for index in indexes):
        raise ValueError("A selected location number is not in the active location list.")
    return [locations[index - 1].id for index in indexes]


def _prompt_password() -> SecretStr:
    if not sys.stdin.isatty():
        raise ValueError("A terminal is required for a hidden password prompt.")
    password = getpass.getpass("Password (12-128 characters): ")
    confirmation = getpass.getpass("Confirm password: ")
    if password != confirmation:
        raise ValueError("Passwords do not match.")
    try:
        validated = PasswordInput(password=password)
    except ValidationError as exc:
        raise ValueError("Password must contain between 12 and 128 characters.") from exc
    password = ""
    confirmation = ""
    return validated.password


def _find_tenant(session: Session, tenant_code: str) -> Tenant | None:
    return session.scalar(
        select(Tenant).where(func.lower(func.trim(Tenant.code)) == tenant_code)
    )


def _verify_created_user(
    session: Session,
    tenant_id: UUID,
    user_identifier: str,
    role_code: str,
    location_ids: list[UUID],
) -> bool:
    row = session.execute(
        select(
            UserAccount.id,
            UserAccount.account_status,
            UserAccount.password_hash.is_not(None),
            TenantMembership.user_identifier,
            TenantMembership.role_code,
            TenantMembership.membership_status,
        )
        .join(TenantMembership, TenantMembership.user_id == UserAccount.id)
        .where(
            TenantMembership.tenant_id == tenant_id,
            func.lower(func.trim(TenantMembership.user_identifier)) == user_identifier.lower(),
        )
    ).one_or_none()
    if (
        row is None
        or row.account_status != "active"
        or not row[2]
        or row.role_code != role_code
        or row.membership_status != "active"
    ):
        return False

    persisted_location_ids = set(
        session.scalars(
            select(MembershipLocation.location_id).where(
                MembershipLocation.tenant_id == tenant_id,
                MembershipLocation.user_id == row.id,
            )
        )
    )
    return persisted_location_ids == set(location_ids)


def main(argv: Sequence[str] | None = None) -> None:
    args, user = _arguments(argv)
    tenant_code = args.tenant_code.strip().lower()
    settings = get_settings()
    if not settings.database_url:
        raise SystemExit("DATABASE_URL must be configured.")

    engine = create_database_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    try:
        with session_factory() as session:
            tenant = _find_tenant(session, tenant_code)
            if tenant is None:
                raise SystemExit(f"Tenant {tenant_code!r} does not exist; no tenant was created.")
            tenant_id = tenant.id
            if session.get(SystemRole, user.role_code) is None:
                raise SystemExit("The built-in role catalog is missing; apply database migrations.")

            ensure_user_identity_available(
                session,
                tenant_id,
                email=str(user.email),
                user_identifier=user.user_identifier,
                allow_existing_identity=False,
            )
            locations = list(
                session.scalars(
                    select(BusinessLocation)
                    .where(
                        BusinessLocation.tenant_id == tenant_id,
                        BusinessLocation.active.is_(True),
                    )
                    .order_by(BusinessLocation.name, BusinessLocation.id)
                )
            )
            try:
                location_ids = _choose_location_ids(locations)
            except ValueError as exc:
                raise SystemExit(str(exc)) from None
            session.rollback()

            try:
                password = _prompt_password()
            except ValueError as exc:
                raise SystemExit(str(exc)) from None
            password_hash = hash_password(password.get_secret_value())
            password = SecretStr("")

            with session.begin():
                tenant = _find_tenant(session, tenant_code)
                if tenant is None or tenant.id != tenant_id:
                    raise ValueError("The selected tenant changed during provisioning.")
                if session.get(SystemRole, user.role_code) is None:
                    raise ValueError("The built-in role catalog changed during provisioning.")
                create_tenant_user_membership(
                    session,
                    tenant_id,
                    name=user.name,
                    user_identifier=user.user_identifier,
                    email=str(user.email),
                    role_code=user.role_code,
                    location_ids=location_ids,
                    password_hash=password_hash,
                    account_status="active",
                    membership_status="active",
                    allow_existing_identity=False,
                )
                if not _verify_created_user(
                    session,
                    tenant_id,
                    user.user_identifier,
                    user.role_code,
                    location_ids,
                ):
                    raise ValueError(
                        "Database verification failed; user creation was rolled back."
                    )
    except HTTPException as exc:
        raise SystemExit(str(exc.detail)) from None
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    except IntegrityError:
        raise SystemExit(
            "User creation conflicted with existing identity or membership data; "
            "no duplicate was created."
        ) from None
    except SQLAlchemyError:
        raise SystemExit(
            "Database operation failed; check DATABASE_URL and the applied schema."
        ) from None
    finally:
        engine.dispose()

    print(
        f"Created active user {user.user_identifier!r} in tenant {tenant_code!r} "
        f"with role {user.role_code!r} and {len(location_ids)} active location assignment(s)."
    )


if __name__ == "__main__":
    main()
