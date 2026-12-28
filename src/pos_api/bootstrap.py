import argparse
import getpass
import re
import sys

from email_validator import EmailNotValidError, validate_email
from pydantic import TypeAdapter
from sqlalchemy import func, select

from pos_api.config import get_settings
from pos_api.db.engine import create_database_engine
from pos_api.db.models import SystemRole, Tenant, TenantMembership, UserAccount
from pos_api.db.session import create_session_factory
from pos_api.schemas.auth import UserIdentifier
from pos_api.services.security import hash_password


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create the first tenant owner using an interactive password prompt."
    )
    parser.add_argument("--tenant-name", required=True)
    parser.add_argument("--tenant-code", required=True)
    parser.add_argument("--owner-name", required=True)
    parser.add_argument("--user-id", required=True)
    parser.add_argument("--email", required=True)
    return parser.parse_args()


def main() -> None:
    args = _arguments()
    tenant_name = args.tenant_name.strip()
    owner_name = args.owner_name.strip()
    if not tenant_name or len(tenant_name) > 200:
        sys.exit("Tenant name must contain 1-200 characters.")
    if not owner_name or len(owner_name) > 200:
        sys.exit("Owner name must contain 1-200 characters.")
    tenant_code = args.tenant_code.strip().lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,39}", tenant_code):
        sys.exit("Tenant code must be 1-40 lowercase letters, digits, or hyphens.")

    try:
        email = validate_email(args.email, check_deliverability=False).normalized.lower()
        user_identifier = TypeAdapter(UserIdentifier).validate_python(args.user_id)
    except (EmailNotValidError, ValueError) as exc:
        sys.exit(str(exc))
    user_identifier = user_identifier.strip().lower()
    password = getpass.getpass("Owner password (12–128 characters): ")
    confirmation = getpass.getpass("Confirm owner password: ")
    if password != confirmation:
        sys.exit("Passwords do not match.")
    if not 12 <= len(password) <= 128:
        sys.exit("Password must contain between 12 and 128 characters.")

    settings = get_settings()
    if not settings.database_url:
        sys.exit("DATABASE_URL must be configured.")
    engine = create_database_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    try:
        with session_factory() as session:
            if session.scalar(
                select(Tenant.id).where(func.lower(func.trim(Tenant.code)) == tenant_code)
            ):
                sys.exit("A tenant with this code already exists.")
            if session.scalar(select(UserAccount.id).where(func.lower(UserAccount.email) == email)):
                sys.exit("This email already belongs to a global identity.")
            if session.scalar(select(SystemRole.code).where(SystemRole.code == "owner")) is None:
                sys.exit("Built-in role catalog is missing; apply the Alembic migrations first.")
            tenant = Tenant(name=tenant_name, code=tenant_code)
            owner = UserAccount(
                name=owner_name,
                email=email,
                password_hash=hash_password(password),
                account_status="active",
            )
            session.add_all([tenant, owner])
            session.flush()
            session.add(
                TenantMembership(
                    tenant_id=tenant.id,
                    user_id=owner.id,
                    user_identifier=user_identifier,
                    role_code="owner",
                    membership_status="active",
                )
            )
            session.commit()
    finally:
        engine.dispose()
    print(f"Tenant {tenant_code!r} and its initial Owner were created.")


if __name__ == "__main__":
    main()
