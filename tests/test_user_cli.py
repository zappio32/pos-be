import builtins
import io
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session

from pos_api import user_cli
from pos_api.config import Settings
from pos_api.db.base import Base
from pos_api.db.models import (
    BUILT_IN_ROLES,
    BusinessLocation,
    MembershipLocation,
    SystemRole,
    Tenant,
    TenantMembership,
    UserAccount,
)
from pos_api.services.security import verify_password


class _InteractiveStdin(io.StringIO):
    def isatty(self) -> bool:
        return True


@pytest.fixture
def database_url(tmp_path: Path) -> Iterator[str]:
    url = URL.create("sqlite", database=str(tmp_path / "cli_test.db")).render_as_string(
        hide_password=False
    )
    engine = create_engine(url)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        tenant = Tenant(name="Existing Company", code="company01")
        session.add(tenant)
        session.flush()
        active_location = BusinessLocation(
            tenant_id=tenant.id,
            name="Main Store",
            code="MAIN",
            location_type="store",
            active=True,
        )
        inactive_location = BusinessLocation(
            tenant_id=tenant.id,
            name="Closed Store",
            code="CLOSED",
            location_type="store",
            active=False,
        )
        session.add_all(
            [tenant, active_location, inactive_location]
            + [SystemRole(code=code, name=name) for code, name in BUILT_IN_ROLES]
        )
        session.commit()
    engine.dispose()
    yield url


def _configure_cli(
    monkeypatch: pytest.MonkeyPatch,
    database_url: str,
    *,
    password: str = "correct horse battery staple",
) -> None:
    monkeypatch.setattr(
        user_cli,
        "get_settings",
        lambda: Settings(_env_file=None, database_url=database_url),
    )
    monkeypatch.setattr(sys, "stdin", _InteractiveStdin())
    password_responses = iter([password, password])
    monkeypatch.setattr(user_cli.getpass, "getpass", lambda _prompt: next(password_responses))
    monkeypatch.setattr(builtins, "input", lambda _prompt: "1")


def _arguments() -> list[str]:
    return [
        "--tenant-code",
        "COMPANY01",
        "--name",
        "Test Admin",
        "--user-id",
        "test-admin",
        "--email",
        "admin@example.com",
        "--role",
        "Admin",
    ]


def test_cli_creates_active_admin_with_selected_active_location(
    database_url: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _configure_cli(monkeypatch, database_url)

    user_cli.main(_arguments())

    engine = create_engine(database_url)
    try:
        with Session(engine) as session:
            user = session.scalar(
                select(UserAccount).where(UserAccount.email == "admin@example.com")
            )
            assert user is not None
            assert user.account_status == "active"
            assert user.password_hash is not None
            assert verify_password(user.password_hash, "correct horse battery staple")

            tenant = session.scalar(select(Tenant).where(Tenant.code == "company01"))
            assert tenant is not None
            membership = session.get(TenantMembership, (tenant.id, user.id))
            assert membership is not None
            assert membership.user_identifier == "test-admin"
            assert membership.role_code == "admin"
            assert membership.membership_status == "active"

            assigned_locations = set(
                session.scalars(
                    select(MembershipLocation.location_id).where(
                        MembershipLocation.user_id == user.id
                    )
                )
            )
            active_location = session.scalar(
                select(BusinessLocation).where(BusinessLocation.code == "MAIN")
            )
            assert active_location is not None
            assert assigned_locations == {active_location.id}
    finally:
        engine.dispose()

    output = capsys.readouterr().out
    assert "Created active user 'test-admin'" in output
    assert "Closed Store" not in output
    assert "correct horse battery staple" not in output
    assert "password_hash" not in output


@pytest.mark.parametrize(
    ("duplicate_field", "duplicate_value"),
    [("email", "admin@example.com"), ("user_identifier", "test-admin")],
)
def test_cli_refuses_duplicate_email_or_tenant_user_id_before_password_prompt(
    database_url: str,
    monkeypatch: pytest.MonkeyPatch,
    duplicate_field: str,
    duplicate_value: str,
) -> None:
    engine = create_engine(database_url)
    with Session(engine) as session:
        tenant = session.scalar(select(Tenant).where(Tenant.code == "company01"))
        assert tenant is not None
        existing = UserAccount(
            name="Existing",
            email=duplicate_value if duplicate_field == "email" else "existing@example.test",
            account_status="active",
        )
        session.add(existing)
        session.flush()
        if duplicate_field == "user_identifier":
            session.add(
                TenantMembership(
                    tenant_id=tenant.id,
                    user_id=existing.id,
                    user_identifier=duplicate_value,
                    role_code="cashier",
                    membership_status="active",
                )
            )
        session.commit()
    engine.dispose()

    _configure_cli(monkeypatch, database_url)
    monkeypatch.setattr(
        user_cli.getpass,
        "getpass",
        lambda _prompt: pytest.fail("Password must not be requested for a duplicate."),
    )
    monkeypatch.setattr(
        builtins,
        "input",
        lambda _prompt: pytest.fail("Locations must not be requested for a duplicate."),
    )

    with pytest.raises(SystemExit, match="already belongs|already in use"):
        user_cli.main(_arguments())


def test_cli_rejects_tenant_without_active_locations(
    database_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine = create_engine(database_url)
    with Session(engine) as session:
        for location in session.scalars(select(BusinessLocation)):
            location.active = False
        session.commit()
    engine.dispose()

    _configure_cli(monkeypatch, database_url)
    monkeypatch.setattr(
        user_cli.getpass,
        "getpass",
        lambda _prompt: pytest.fail("Password must not be requested without active locations."),
    )

    with pytest.raises(SystemExit, match="No active tenant locations"):
        user_cli.main(_arguments())


def test_cli_rejects_owner_role_and_short_password(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with pytest.raises(ValueError, match="cannot create an Owner"):
        user_cli._role_code("Owner")

    monkeypatch.setattr(sys, "stdin", _InteractiveStdin())
    password_responses = iter(["short", "short"])
    monkeypatch.setattr(user_cli.getpass, "getpass", lambda _prompt: next(password_responses))
    with pytest.raises(ValueError, match="12 and 128"):
        user_cli._prompt_password()
