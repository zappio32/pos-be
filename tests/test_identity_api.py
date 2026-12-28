from datetime import timedelta
from uuid import UUID

import pytest
from fastapi.routing import APIRoute
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.pool import StaticPool

from pos_api.config import Settings
from pos_api.db.base import Base
from pos_api.db.models import (
    BUILT_IN_ROLES,
    AuthSession,
    BusinessLocation,
    IdentityToken,
    MembershipLocation,
    SecurityAuditEvent,
    SystemRole,
    Tenant,
    TenantMembership,
    UserAccount,
)
from pos_api.db.session import create_session_factory
from pos_api.main import create_app
from pos_api.services.permissions import ROLE_PERMISSIONS, may_assign_role
from pos_api.services.security import digest_token, hash_password, utc_now

ORIGIN = "http://localhost:5173"
PASSWORD = "correct horse battery staple"


@pytest.fixture
def api_state():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    event.listen(
        engine,
        "connect",
        lambda connection, _: connection.execute("PRAGMA foreign_keys=ON"),
    )
    Base.metadata.create_all(engine)
    app = create_app(
        Settings(
            database_url=None,
            cors_origins=[ORIGIN],
            session_cookie_secure=False,
        )
    )
    app.state.database_engine = engine
    app.state.session_factory = create_session_factory(engine)
    with app.state.session_factory() as session:
        session.add_all(SystemRole(code=code, name=name) for code, name in BUILT_IN_ROLES)
        tenant_a = Tenant(name="Tenant A", code="tenant-a")
        tenant_b = Tenant(name="Tenant B", code="tenant-b")
        owner = UserAccount(
            name="Tenant A Owner",
            email="owner@example.test",
            password_hash=hash_password(PASSWORD),
            account_status="active",
        )
        other_user = UserAccount(
            name="Tenant B User",
            email="other@example.test",
            password_hash=hash_password(PASSWORD),
            account_status="active",
        )
        session.add_all([tenant_a, tenant_b, owner, other_user])
        session.flush()
        owner_membership = TenantMembership(
            tenant_id=tenant_a.id,
            user_id=owner.id,
            user_identifier="owner",
            role_code="owner",
            membership_status="active",
        )
        other_membership = TenantMembership(
            tenant_id=tenant_b.id,
            user_id=other_user.id,
            user_identifier="other",
            role_code="cashier",
            membership_status="active",
        )
        location_a = BusinessLocation(
            tenant_id=tenant_a.id,
            name="A Store",
            location_type="store",
            active=True,
        )
        location_a_other = BusinessLocation(
            tenant_id=tenant_a.id,
            name="A Warehouse",
            location_type="warehouse",
            active=True,
        )
        location_b = BusinessLocation(
            tenant_id=tenant_b.id,
            name="B Store",
            location_type="store",
            active=True,
        )
        session.add_all(
            [owner_membership, other_membership, location_a, location_a_other, location_b]
        )
        session.flush()
        session.add_all(
            [
                MembershipLocation(
                    tenant_id=tenant_a.id,
                    user_id=owner.id,
                    location_id=location_a.id,
                ),
                MembershipLocation(
                    tenant_id=tenant_b.id,
                    user_id=other_user.id,
                    location_id=location_b.id,
                ),
            ]
        )
        session.flush()
        session.commit()
        ids = {
            "tenant_a": tenant_a.id,
            "tenant_b": tenant_b.id,
            "owner": owner.id,
            "other_user": other_user.id,
            "location_a": location_a.id,
            "location_a_other": location_a_other.id,
            "location_b": location_b.id,
        }

    yield app, ids
    engine.dispose()


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def login(client: AsyncClient, *, tenant: str = "tenant-a", user: str = "owner") -> None:
    response = await client.post(
        "/api/v1/auth/login",
        json={
            "tenant_code": tenant,
            "user_identifier": user,
            "password": PASSWORD,
        },
        headers={"Origin": ORIGIN},
    )
    assert response.status_code == 200


@pytest.mark.anyio
async def test_login_session_csrf_logout_and_secret_fields(api_state) -> None:
    app, _ = api_state
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        rejected_origin = await client.post(
            "/api/v1/auth/login",
            json={
                "tenant_code": "tenant-a",
                "user_identifier": "owner",
                "password": PASSWORD,
            },
            headers={"Origin": "https://not-allowed.example"},
        )
        assert rejected_origin.status_code == 403

        response = await client.post(
            "/api/v1/auth/login",
            json={
                "tenant_code": " TENANT-A ",
                "user_identifier": "OWNER",
                "password": PASSWORD,
            },
            headers={"Origin": ORIGIN},
        )
        assert response.status_code == 200
        assert set(response.json()) == {"user_id", "name", "tenant_id", "tenant_name", "role_code"}
        cookie_header = response.headers["set-cookie"]
        assert "pos_session=" in cookie_header
        assert "HttpOnly" in cookie_header
        assert "pos_csrf=" in cookie_header
        assert "password" not in response.text.lower()

        current = await client.get("/api/v1/auth/session")
        assert current.status_code == 200
        assert current.json()["role_code"] == "owner"
        assert "users.manage" in current.json()["permissions"]

        rejected_logout = await client.post(
            "/api/v1/auth/logout",
            headers={"Origin": ORIGIN},
        )
        assert rejected_logout.status_code == 403

        csrf = client.cookies.get("pos_csrf")
        logout = await client.post(
            "/api/v1/auth/logout",
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert logout.status_code == 204
        assert (await client.get("/api/v1/auth/session")).status_code == 401


@pytest.mark.anyio
async def test_invalid_login_is_generic_and_rate_limited(api_state) -> None:
    app, ids = api_state
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        invalid_user = await client.post(
            "/api/v1/auth/login",
            json={
                "tenant_code": "tenant-a",
                "user_identifier": "missing",
                "password": PASSWORD,
            },
            headers={"Origin": ORIGIN},
        )
        invalid_password = await client.post(
            "/api/v1/auth/login",
            json={
                "tenant_code": "tenant-a",
                "user_identifier": "owner",
                "password": "wrong password value",
            },
            headers={"Origin": ORIGIN},
        )
        assert invalid_user.status_code == invalid_password.status_code == 401
        assert invalid_user.json() == invalid_password.json() == {"detail": "Invalid credentials"}

        for _ in range(4):
            await client.post(
                "/api/v1/auth/login",
                json={
                    "tenant_code": "tenant-a",
                    "user_identifier": "owner",
                    "password": "wrong password value",
                },
                headers={"Origin": ORIGIN},
            )
        locked_login = await client.post(
            "/api/v1/auth/login",
            json={
                "tenant_code": "tenant-a",
                "user_identifier": "owner",
                "password": PASSWORD,
            },
            headers={"Origin": ORIGIN},
        )
        assert locked_login.status_code == 401
        assert locked_login.json() == {"detail": "Invalid credentials"}
        with app.state.session_factory() as session:
            owner_membership = session.get(
                TenantMembership,
                (ids["tenant_a"], ids["owner"]),
            )
            assert owner_membership is not None
            assert owner_membership.login_failure_count == 5
            assert owner_membership.login_locked_until is not None
            failures = session.scalars(
                select(SecurityAuditEvent).where(
                    SecurityAuditEvent.tenant_id == ids["tenant_a"],
                    SecurityAuditEvent.actor_user_id == ids["owner"],
                    SecurityAuditEvent.action == "auth.login",
                    SecurityAuditEvent.result == "failure",
                )
            ).all()
            assert len(failures) == 6


@pytest.mark.anyio
async def test_expired_and_revoked_sessions_are_rejected(api_state) -> None:
    app, ids = api_state
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        await login(client)
        token = client.cookies.get("pos_session")
        with app.state.session_factory() as session:
            auth_session = session.scalar(
                select(AuthSession).where(AuthSession.token_digest == digest_token(token))
            )
            assert auth_session is not None
            auth_session.last_activity_at = utc_now() - timedelta(minutes=31)
            session.commit()
        assert (await client.get("/api/v1/auth/session")).status_code == 401

        await login(client)
        token = client.cookies.get("pos_session")
        with app.state.session_factory() as session:
            auth_session = session.scalar(
                select(AuthSession).where(AuthSession.token_digest == digest_token(token))
            )
            assert auth_session is not None
            auth_session.absolute_expires_at = utc_now() - timedelta(seconds=1)
            session.commit()
        assert (await client.get("/api/v1/auth/session")).status_code == 401

        await login(client)
        token = client.cookies.get("pos_session")
        with app.state.session_factory() as session:
            auth_session = session.scalar(
                select(AuthSession).where(AuthSession.token_digest == digest_token(token))
            )
            assert auth_session is not None
            auth_session.revoked_at = utc_now()
            session.commit()
        assert (await client.get("/api/v1/auth/session")).status_code == 401


@pytest.mark.anyio
async def test_active_session_limit_is_enforced(api_state) -> None:
    app, ids = api_state
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        for _ in range(5):
            response = await client.post(
                "/api/v1/auth/login",
                json={
                    "tenant_code": "tenant-a",
                    "user_identifier": "owner",
                    "password": PASSWORD,
                },
                headers={"Origin": ORIGIN},
            )
            assert response.status_code == 200
        limited = await client.post(
            "/api/v1/auth/login",
            json={
                "tenant_code": "tenant-a",
                "user_identifier": "owner",
                "password": PASSWORD,
            },
            headers={"Origin": ORIGIN},
        )
        assert limited.status_code == 409
        with app.state.session_factory() as session:
            assert (
                session.scalar(
                    select(func.count())
                    .select_from(AuthSession)
                    .where(
                        AuthSession.tenant_id == ids["tenant_a"],
                        AuthSession.user_id == ids["owner"],
                        AuthSession.revoked_at.is_(None),
                    )
                )
                == 5
            )


@pytest.mark.anyio
async def test_tenant_scoping_location_checks_and_role_permissions(api_state) -> None:
    app, ids = api_state
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        await login(client)
        users = await client.get("/api/v1/users")
        assert users.status_code == 200
        assert users.json()["total"] == 1
        assert users.json()["items"][0]["id"] == str(ids["owner"])
        locations = await client.get("/api/v1/locations")
        assert locations.status_code == 200
        assert {item["id"] for item in locations.json()} == {
            str(ids["location_a"]),
            str(ids["location_a_other"]),
        }
        assert {
            item["id"] for item in (await client.get("/api/v1/auth/session")).json()["locations"]
        } == {
            str(ids["location_a"]),
            str(ids["location_a_other"]),
        }

        csrf = client.cookies.get("pos_csrf")
        foreign_location = await client.post(
            "/api/v1/auth/location",
            json={"location_id": str(ids["location_b"])},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert foreign_location.status_code == 404

        valid_location = await client.post(
            "/api/v1/auth/location",
            json={"location_id": str(ids["location_a"])},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert valid_location.status_code == 200
        assert valid_location.json()["current_location_id"] == str(ids["location_a"])

        owner_location = await client.post(
            "/api/v1/auth/location",
            json={"location_id": str(ids["location_a_other"])},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert owner_location.status_code == 200
        assert owner_location.json()["current_location_id"] == str(ids["location_a_other"])
        current_session = await client.get("/api/v1/auth/session")
        assert current_session.json()["current_location_id"] == str(ids["location_a_other"])

        roles = await client.get("/api/v1/roles")
        assert roles.status_code == 200
        assert len(roles.json()) == 13
        audit = await client.get("/api/v1/audit-events")
        assert audit.status_code == 200
        assert audit.json()["total"] >= 1


@pytest.mark.anyio
async def test_invite_without_delivery_configuration_has_no_side_effect(api_state) -> None:
    app, ids = api_state
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        await login(client)
        csrf = client.cookies.get("pos_csrf")
        response = await client.post(
            "/api/v1/users",
            json={
                "name": "New Staff",
                "user_identifier": "new.staff",
                "email": "new.staff@example.com",
                "role_code": "cashier",
                "location_ids": [],
            },
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert response.status_code == 503, response.text
        with app.state.session_factory() as session:
            assert (
                session.scalar(
                    select(TenantMembership.user_id).where(
                        TenantMembership.tenant_id == ids["tenant_a"],
                        TenantMembership.user_identifier == "new.staff",
                    )
                )
                is None
            )


def test_admin_cannot_assign_owner_and_fixed_roles_default_deny() -> None:
    assert not may_assign_role("admin", "owner")
    assert may_assign_role("admin", "cashier")
    assert not may_assign_role("cashier", "store_manager")


def test_role_permissions_match_the_approved_allowlists() -> None:
    assert ROLE_PERMISSIONS["owner"] == {
        "users.read",
        "users.manage",
        "roles.read",
        "audit.read",
        "company.read",
        "company.manage",
        "locations.read",
        "locations.manage",
        "products.read",
        "products.manage",
        "suppliers.read",
        "suppliers.manage",
        "purchases.read",
        "purchases.create",
        "purchases.update",
        "purchases.approve",
        "purchases.cancel",
        "sales.read",
        "sales.manage",
        "sales.approve",
        "sales.cancel",
    }
    assert ROLE_PERMISSIONS["admin"] == {
        "users.read",
        "users.manage",
        "roles.read",
        "products.read",
        "products.manage",
        "locations.read",
        "suppliers.read",
        "suppliers.manage",
        "purchases.read",
        "purchases.create",
        "purchases.update",
        "purchases.approve",
        "purchases.cancel",
        "sales.read",
        "sales.manage",
        "sales.approve",
        "sales.cancel",
    }
    assert ROLE_PERMISSIONS["store_manager"] == {
        "products.read",
        "products.manage",
        "locations.read",
        "suppliers.read",
        "suppliers.manage",
        "purchases.read",
        "purchases.create",
        "purchases.update",
        "purchases.approve",
        "purchases.cancel",
        "sales.read",
        "sales.manage",
        "sales.approve",
        "sales.cancel",
    }
    assert ROLE_PERMISSIONS["auditor"] == {"users.read", "audit.read"}
    assert ROLE_PERMISSIONS["internal_auditor"] == {"users.read", "audit.read"}
    assert all(
        not permissions
        for role, permissions in ROLE_PERMISSIONS.items()
        if role not in {
            "owner",
            "admin",
            "store_manager",
            "auditor",
            "internal_auditor",
        }
    )


@pytest.mark.anyio
async def test_company_profile_is_tenant_scoped_and_code_is_immutable(api_state) -> None:
    app, ids = api_state
    with app.state.session_factory() as session:
        other_owner = UserAccount(
            name="Tenant B Owner",
            email="owner-b@example.test",
            password_hash=hash_password(PASSWORD),
            account_status="active",
        )
        session.add(other_owner)
        session.flush()
        session.add(
            TenantMembership(
                tenant_id=ids["tenant_b"],
                user_id=other_owner.id,
                user_identifier="owner-b",
                role_code="owner",
                membership_status="active",
            )
        )
        session.commit()

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        await login(client)
        initial = await client.get("/api/v1/company")
        assert initial.status_code == 200
        assert initial.json()["name"] == "Tenant A"
        assert initial.json()["code"] == "tenant-a"

        csrf = client.cookies.get("pos_csrf")
        updated = await client.patch(
            "/api/v1/company",
            json={
                "name": "Tenant A Legal Name",
                "contact_email": "office@example.com",
                "contact_phone": "+971 50 123 4567",
                "registered_address": "Business address",
                "name_ar": "Tenant A Arabic Name",
                "vat_trn": "123456789012345",
                "vat_registered": True,
                "emirate": "Dubai",
                "jurisdiction": "Mainland",
                "business_type": "General retail",
            },
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert updated.status_code == 200, updated.text
        assert updated.json()["name"] == "Tenant A Legal Name"
        assert updated.json()["code"] == "tenant-a"
        assert updated.json()["vat_trn"] == "123456789012345"
        with app.state.session_factory() as session:
            event = session.scalar(
                select(SecurityAuditEvent)
                .where(
                    SecurityAuditEvent.tenant_id == ids["tenant_a"],
                    SecurityAuditEvent.action == "company.profile.update",
                )
                .order_by(SecurityAuditEvent.created_at.desc())
                .limit(1)
            )
            assert event is not None
            assert event.actor_user_id == ids["owner"]
            assert event.result == "success"

        immutable_code = await client.patch(
            "/api/v1/company",
            json={"code": "changed"},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert immutable_code.status_code == 422
        invalid_profile = await client.patch(
            "/api/v1/company",
            json={"contact_email": "not-an-email", "vat_trn": "123"},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert invalid_profile.status_code == 422

        await login(client, tenant="tenant-b", user="owner-b")
        other_company = await client.get("/api/v1/company")
        assert other_company.status_code == 200
        assert other_company.json()["name"] == "Tenant B"
        assert other_company.json()["code"] == "tenant-b"


@pytest.mark.anyio
async def test_location_management_and_existing_user_location_scope(api_state) -> None:
    app, ids = api_state
    with app.state.session_factory() as session:
        admin = UserAccount(
            name="Tenant A Admin",
            email="admin-location@example.test",
            password_hash=hash_password(PASSWORD),
            account_status="active",
        )
        session.add(admin)
        session.flush()
        session.add(
            TenantMembership(
                tenant_id=ids["tenant_a"],
                user_id=admin.id,
                user_identifier="admin-location",
                role_code="admin",
                membership_status="active",
            )
        )
        session.flush()
        session.add(
            MembershipLocation(
                tenant_id=ids["tenant_a"],
                user_id=admin.id,
                location_id=ids["location_a"],
            )
        )
        session.commit()

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        await login(client)
        csrf = client.cookies.get("pos_csrf")
        created = await client.post(
            "/api/v1/locations",
            json={
                "name": "Main Branch",
                "code": "MAIN",
                "name_ar": "Main Branch Arabic",
                "contact_phone": "+971501234567",
                "address": "Branch address",
                "address_ar": "Branch address Arabic",
                "emirate": "Dubai",
                "location_type": "branch",
            },
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert created.status_code == 201, created.text
        assert created.json()["address"] == "Branch address"
        assert created.json()["emirate"] == "Dubai"
        branch_id = created.json()["id"]
        with app.state.session_factory() as session:
            event = session.scalar(
                select(SecurityAuditEvent).where(
                    SecurityAuditEvent.tenant_id == ids["tenant_a"],
                    SecurityAuditEvent.action == "location.create",
                    SecurityAuditEvent.location_id == UUID(branch_id),
                )
            )
            assert event is not None
            assert event.actor_user_id == ids["owner"]

        duplicate_code = await client.post(
            "/api/v1/locations",
            json={
                "name": "Duplicate Branch",
                "code": "main",
                "location_type": "branch",
            },
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert duplicate_code.status_code == 409

        invalid_type = await client.post(
            "/api/v1/locations",
            json={"name": "Invalid", "location_type": "stock_location"},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert invalid_type.status_code == 422

        deactivated = await client.patch(
            f"/api/v1/locations/{branch_id}",
            json={"active": False},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert deactivated.status_code == 200
        assert deactivated.json()["active"] is False
        active_locations = await client.get("/api/v1/locations")
        assert branch_id not in {location["id"] for location in active_locations.json()}
        all_locations = await client.get("/api/v1/locations/manage")
        assert branch_id in {location["id"] for location in all_locations.json()}

        foreign_update = await client.patch(
            f"/api/v1/locations/{ids['location_b']}",
            json={"name": "Attempted cross-tenant edit"},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert foreign_update.status_code == 404

        await login(client, user="admin-location")
        existing_assignment_list = await client.get("/api/v1/locations")
        assert existing_assignment_list.status_code == 200
        assert {item["id"] for item in existing_assignment_list.json()} == {
            str(ids["location_a"])
        }
        inactive_access = await client.get("/api/v1/locations/manage")
        assert inactive_access.status_code == 200
        assert all(location["active"] is True for location in inactive_access.json())
        assert branch_id not in {
            location["id"] for location in inactive_access.json()
        }
        denied_create = await client.post(
            "/api/v1/locations",
            json={"name": "Forbidden", "location_type": "store"},
            headers={
                "Origin": ORIGIN,
                "X-CSRF-Token": client.cookies.get("pos_csrf"),
            },
        )
        assert denied_create.status_code == 403

        await login(client, tenant="tenant-b", user="other")
        denied_company = await client.get("/api/v1/company")
        assert denied_company.status_code == 403
        denied_locations = await client.get("/api/v1/locations")
        assert denied_locations.status_code == 403


@pytest.mark.anyio
async def test_invitation_code_is_single_use_and_never_placed_in_url(
    api_state, monkeypatch
) -> None:
    app, ids = api_state
    app.state.settings = Settings(
        database_url=None,
        cors_origins=[ORIGIN],
        session_cookie_secure=False,
        app_public_url="http://localhost:5173",
    )
    delivered: list[dict[str, str]] = []

    def capture_email(settings, address, *, subject, url, one_time_code):
        delivered.append(
            {
                "address": address,
                "subject": subject,
                "url": url,
                "one_time_code": one_time_code,
            }
        )

    monkeypatch.setattr("pos_api.routers.users.send_identity_link", capture_email)
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        await login(client)
        csrf = client.cookies.get("pos_csrf")
        created = await client.post(
            "/api/v1/users",
            json={
                "name": "Invited Staff",
                "user_identifier": "invited.staff",
                "email": "invited.staff@example.com",
                "role_code": "cashier",
                "location_ids": [str(ids["location_a"])],
            },
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert created.status_code == 201
        assert created.json()["membership_status"] == "invited"
        assert delivered[0]["address"] == "invited.staff@example.com"
        assert delivered[0]["one_time_code"] not in delivered[0]["url"]
        first_invitation_code = delivered[0]["one_time_code"]
        resent = await client.post(
            f"/api/v1/users/{created.json()['id']}/resend-invite",
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert resent.status_code == 204
        assert len(delivered) == 2
        invitation_code = delivered[1]["one_time_code"]
        assert invitation_code != first_invitation_code

        superseded = await client.post(
            "/api/v1/auth/invite/accept",
            json={"token": first_invitation_code, "password": PASSWORD},
            headers={"Origin": ORIGIN},
        )
        assert superseded.status_code == 400

        accepted = await client.post(
            "/api/v1/auth/invite/accept",
            json={"token": invitation_code, "password": PASSWORD},
            headers={"Origin": ORIGIN},
        )
        assert accepted.status_code == 204
        reused = await client.post(
            "/api/v1/auth/invite/accept",
            json={"token": invitation_code, "password": PASSWORD},
            headers={"Origin": ORIGIN},
        )
        assert reused.status_code == 400

        new_login = await client.post(
            "/api/v1/auth/login",
            json={
                "tenant_code": "tenant-a",
                "user_identifier": "INVITED.STAFF",
                "password": PASSWORD,
            },
            headers={"Origin": ORIGIN},
        )
        assert new_login.status_code == 200
        new_session = await client.get("/api/v1/auth/session")
        assert new_session.json()["role_code"] == "cashier"
        assert new_session.json()["locations"][0]["id"] == str(ids["location_a"])

    with app.state.session_factory() as session:
        membership = session.scalar(
            select(TenantMembership).where(
                TenantMembership.tenant_id == ids["tenant_a"],
                TenantMembership.user_identifier == "invited.staff",
            )
        )
        assert membership is not None
        account = session.get(UserAccount, membership.user_id)
        assert account is not None and account.password_hash is not None
        token = session.scalar(
            select(IdentityToken).where(
                IdentityToken.user_id == membership.user_id,
                IdentityToken.purpose == "invite",
            )
        )
        assert token is not None and token.consumed_at is not None


@pytest.mark.anyio
async def test_cross_tenant_update_hidden_admin_owner_assignment_denied_and_disable_revokes(
    api_state,
) -> None:
    app, ids = api_state
    with app.state.session_factory() as session:
        admin = UserAccount(
            name="Tenant A Admin",
            email="admin@example.com",
            password_hash=hash_password(PASSWORD),
            account_status="active",
        )
        staff = UserAccount(
            name="Tenant A Staff",
            email="staff@example.com",
            password_hash=hash_password(PASSWORD),
            account_status="active",
        )
        session.add_all([admin, staff])
        session.flush()
        session.add_all(
            [
                TenantMembership(
                    tenant_id=ids["tenant_a"],
                    user_id=admin.id,
                    user_identifier="admin",
                    role_code="admin",
                    membership_status="active",
                ),
                TenantMembership(
                    tenant_id=ids["tenant_a"],
                    user_id=staff.id,
                    user_identifier="staff",
                    role_code="cashier",
                    membership_status="active",
                ),
            ]
        )
        session.flush()
        session.add_all(
            [
                MembershipLocation(
                    tenant_id=ids["tenant_a"],
                    user_id=admin.id,
                    location_id=ids["location_a"],
                ),
                MembershipLocation(
                    tenant_id=ids["tenant_a"],
                    user_id=staff.id,
                    location_id=ids["location_a"],
                ),
            ]
        )
        session.commit()
        staff_id = staff.id

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        await login(client, user="admin")
        csrf = client.cookies.get("pos_csrf")
        locations = await client.get("/api/v1/locations")
        assert locations.status_code == 200
        assert {item["id"] for item in locations.json()} == {str(ids["location_a"])}

        unassigned_location = await client.post(
            "/api/v1/auth/location",
            json={"location_id": str(ids["location_a_other"])},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert unassigned_location.status_code == 404

        out_of_scope_assignment = await client.post(
            "/api/v1/users",
            json={
                "name": "Out of scope",
                "user_identifier": "out.of.scope",
                "email": "out.of.scope@example.com",
                "role_code": "cashier",
                "location_ids": [str(ids["location_a_other"])],
            },
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert out_of_scope_assignment.status_code == 403
        cross_tenant = await client.patch(
            f"/api/v1/users/{ids['other_user']}",
            json={"membership_status": "disabled"},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert cross_tenant.status_code == 404

        owner_update = await client.patch(
            f"/api/v1/users/{ids['owner']}",
            json={"membership_status": "disabled"},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert owner_update.status_code == 403

        forbidden_role = await client.patch(
            f"/api/v1/users/{staff_id}",
            json={"role_code": "owner"},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert forbidden_role.status_code == 403

        profile_update = await client.patch(
            f"/api/v1/users/{staff_id}",
            json={"name": "Renamed Staff", "email": "renamed.staff@example.com"},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert profile_update.status_code == 200
        assert profile_update.json()["name"] == "Renamed Staff"
        assert profile_update.json()["email"] == "renamed.staff@example.com"

        disabled = await client.patch(
            f"/api/v1/users/{staff_id}",
            json={"membership_status": "disabled"},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert disabled.status_code == 200
        with app.state.session_factory() as session:
            assert (
                session.scalar(
                    select(AuthSession.id).where(
                        AuthSession.user_id == staff_id,
                        AuthSession.revoked_at.is_(None),
                    )
                )
                is None
            )


@pytest.mark.anyio
async def test_permission_denial_is_audited_and_api_routes_are_unique(api_state) -> None:
    app, _ = api_state
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        await login(client, tenant="tenant-b", user="other")
        denied = await client.get("/api/v1/users")
        assert denied.status_code == 403

    route_pairs = [
        (method, route.path)
        for route in app.routes
        if isinstance(route, APIRoute)
        for method in route.methods or ()
    ]
    assert len(route_pairs) == len(set(route_pairs))
    with app.state.session_factory() as session:
        assert session.scalar(
            select(SecurityAuditEvent.id).where(
                SecurityAuditEvent.tenant_id.is_not(None),
                SecurityAuditEvent.action == "access.users.read",
                SecurityAuditEvent.result == "denied",
            )
        )


@pytest.mark.anyio
async def test_password_reset_code_is_single_use_and_revokes_existing_sessions(
    api_state, monkeypatch
) -> None:
    app, ids = api_state
    app.state.settings = Settings(
        database_url=None,
        cors_origins=[ORIGIN],
        session_cookie_secure=False,
        app_public_url="http://localhost:5173",
    )
    delivered: list[dict[str, str]] = []

    def capture_email(settings, address, *, subject, url, one_time_code):
        delivered.append(
            {
                "address": address,
                "subject": subject,
                "url": url,
                "one_time_code": one_time_code,
            }
        )

    monkeypatch.setattr("pos_api.routers.users.send_identity_link", capture_email)
    new_password = "a different correct password"
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        await login(client)
        csrf = client.cookies.get("pos_csrf")
        requested = await client.post(
            f"/api/v1/users/{ids['owner']}/password-reset",
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert requested.status_code == 204
        assert delivered[0]["one_time_code"] not in delivered[0]["url"]

        completed = await client.post(
            "/api/v1/auth/password-reset/complete",
            json={"token": delivered[0]["one_time_code"], "password": new_password},
            headers={"Origin": ORIGIN},
        )
        assert completed.status_code == 204
        assert (await client.get("/api/v1/auth/session")).status_code == 401
        reused = await client.post(
            "/api/v1/auth/password-reset/complete",
            json={"token": delivered[0]["one_time_code"], "password": new_password},
            headers={"Origin": ORIGIN},
        )
        assert reused.status_code == 400

        relogin = await client.post(
            "/api/v1/auth/login",
            json={
                "tenant_code": "tenant-a",
                "user_identifier": "owner",
                "password": new_password,
            },
            headers={"Origin": ORIGIN},
        )
        assert relogin.status_code == 200


@pytest.mark.anyio
async def test_product_catalogue_crud_tenant_scope_and_duplicates(api_state) -> None:
    app, _ = api_state
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        await login(client)
        csrf = client.cookies.get("pos_csrf")
        headers = {"Origin": ORIGIN, "X-CSRF-Token": csrf}

        unit = await client.post(
            "/api/v1/product-units",
            json={"name": "Piece", "code": "EA", "decimals": 0, "active": True},
            headers=headers,
        )
        assert unit.status_code == 201
        unit_id = unit.json()["id"]

        category = await client.post(
            "/api/v1/product-categories",
            json={"name": "Accessories", "active": True},
            headers=headers,
        )
        assert category.status_code == 201
        category_id = category.json()["id"]

        brand = await client.post(
            "/api/v1/product-brands",
            json={"name": "Example Brand", "active": True},
            headers=headers,
        )
        assert brand.status_code == 201
        brand_id = brand.json()["id"]

        product = await client.post(
            "/api/v1/products",
            json={
                "name": "USB Cable",
                "sku": "USB-001",
                "barcode": "100000000001",
                "category_id": category_id,
                "brand_id": brand_id,
                "unit_id": unit_id,
                "selling_price": "12.50",
                "vat_code": "SR",
                "product_type": "stocked",
                "track_type": "quantity",
                "track_expiry": False,
                "active": True,
            },
            headers=headers,
        )
        assert product.status_code == 201
        product_id = product.json()["id"]
        assert product.json()["selling_price"] == "12.50"

        duplicate = await client.post(
            "/api/v1/products",
            json={
                "name": "Duplicate",
                "sku": "usb-001",
                "unit_id": unit_id,
            },
            headers=headers,
        )
        assert duplicate.status_code == 409

        listed = await client.get("/api/v1/products?search=USB")
        assert listed.status_code == 200
        assert listed.json()["total"] == 1

        updated = await client.patch(
            f"/api/v1/products/{product_id}",
            json={"active": False, "selling_price": "15.00"},
            headers=headers,
        )
        assert updated.status_code == 200
        assert updated.json()["active"] is False
        assert updated.json()["selling_price"] == "15.00"


@pytest.mark.anyio
async def test_supplier_and_purchase_order_workflow(api_state) -> None:
    app, ids = api_state
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        await login(client)
        csrf = client.cookies.get("pos_csrf")
        headers = {"Origin": ORIGIN, "X-CSRF-Token": csrf}

        supplier = await client.post(
            "/api/v1/suppliers",
            json={
                "name": "Acme Supplies",
                "phone": "+971500000001",
                "currency": "AED",
                "payment_terms_days": 30,
            },
            headers=headers,
        )
        assert supplier.status_code == 201
        supplier_id = supplier.json()["id"]
        assert supplier.json()["code"].startswith("SUP-")

        supplier_updated = await client.patch(
            f"/api/v1/suppliers/{supplier_id}",
            json={"phone": "+971500000002", "active": True},
            headers=headers,
        )
        assert supplier_updated.status_code == 200
        assert supplier_updated.json()["phone"] == "+971500000002"

        duplicate = await client.post(
            "/api/v1/suppliers",
            json={"name": "acme supplies", "currency": "AED"},
            headers=headers,
        )
        assert duplicate.status_code == 409

        unit = await client.post(
            "/api/v1/product-units",
            json={"name": "Piece", "code": "EA", "decimals": 0},
            headers=headers,
        )
        assert unit.status_code == 201
        unit_id = unit.json()["id"]
        product = await client.post(
            "/api/v1/products",
            json={
                "name": "Test cable",
                "unit_id": unit_id,
                "selling_price": "10.00",
                "vat_code": "SR",
            },
            headers=headers,
        )
        assert product.status_code == 201
        product_id = product.json()["id"]

        order = await client.post(
            "/api/v1/purchase-orders",
            json={
                "supplier_id": supplier_id,
                "location_id": str(ids["location_a"]),
                "order_date": "2026-12-26",
                "prices_include_tax": True,
                "items": [
                    {
                        "product_id": product_id,
                        "quantity": "2",
                        "unit_price": "10.00",
                        "discount_percent": "10",
                    }
                ],
            },
            headers=headers,
        )
        assert order.status_code == 201
        order_json = order.json()
        assert order_json["status"] == "draft"
        assert order_json["number"].startswith("PO-")
        assert order_json["grand_total"] == "18.00"

        detail = await client.get(f"/api/v1/purchase-orders/{order_json['id']}")
        assert detail.status_code == 200
        assert len(detail.json()["items"]) == 1

        valid_update = await client.patch(
            f"/api/v1/purchase-orders/{order_json['id']}",
            json={
                "expected_date": "2026-12-31",
                "items": [
                    {
                        "product_id": product_id,
                        "quantity": "3",
                        "unit_price": "10.00",
                        "discount_percent": "10",
                    }
                ],
            },
            headers=headers,
        )
        assert valid_update.status_code == 200
        assert valid_update.json()["grand_total"] == "27.00"

        empty_update = await client.patch(
            f"/api/v1/purchase-orders/{order_json['id']}",
            json={"items": []},
            headers=headers,
        )
        assert empty_update.status_code == 422

        changed = await client.post(
            f"/api/v1/purchase-orders/{order_json['id']}/status",
            json={"status": "waiting_for_approval"},
            headers=headers,
        )
        assert changed.status_code == 200
        assert changed.json()["status"] == "waiting_for_approval"

        invalid = await client.post(
            f"/api/v1/purchase-orders/{order_json['id']}/status",
            json={"status": "draft"},
            headers=headers,
        )
        assert invalid.status_code == 409

        cancelled = await client.post(
            f"/api/v1/purchase-orders/{order_json['id']}/cancel",
            headers=headers,
        )
        assert cancelled.status_code == 200
        assert cancelled.json()["status"] == "cancelled"


@pytest.mark.anyio
async def test_admin_and_store_manager_get_active_locations_for_purchasing(api_state) -> None:
    app, ids = api_state
    with app.state.session_factory() as session:
        tenant = session.scalar(select(Tenant).where(Tenant.code == "tenant-a"))
        assert tenant is not None
        inactive_location = BusinessLocation(
            tenant_id=tenant.id,
            name="Inactive Location",
            location_type="warehouse",
            active=False,
        )
        admin = UserAccount(
            name="Tenant A Admin",
            email="admin-purchasing@example.test",
            password_hash=hash_password(PASSWORD),
            account_status="active",
        )
        store_manager = UserAccount(
            name="Tenant A Store Manager",
            email="store-purchasing@example.test",
            password_hash=hash_password(PASSWORD),
            account_status="active",
        )
        session.add_all([inactive_location, admin, store_manager])
        session.flush()
        session.add_all([
            TenantMembership(
                tenant_id=tenant.id,
                user_id=admin.id,
                user_identifier="purchasing-admin",
                role_code="admin",
                membership_status="active",
            ),
            TenantMembership(
                tenant_id=tenant.id,
                user_id=store_manager.id,
                user_identifier="purchasing-store",
                role_code="store_manager",
                membership_status="active",
            ),
        ])
        session.commit()

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        for user_identifier in ("purchasing-admin", "purchasing-store"):
            await login(client, user=user_identifier)
            response = await client.get("/api/v1/locations/manage")
            assert response.status_code == 200
            locations = response.json()
            assert all(location["active"] is True for location in locations)
            assert all(location["name"] != "Inactive Location" for location in locations)


@pytest.mark.anyio
async def test_customer_quotation_and_sales_order_workflow(api_state) -> None:
    app, ids = api_state
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        await login(client)
        csrf = client.cookies.get("pos_csrf")
        headers = {"Origin": ORIGIN, "X-CSRF-Token": csrf}

        customer = await client.post(
            "/api/v1/customers",
            json={
                "name": "Walk-in Customer",
                "customer_type": "individual",
                "phone": "+971500000010",
                "email": "walk-in@example.com",
                "currency": "AED",
                "payment_terms_days": 0,
                "price_list": "usual",
            },
            headers=headers,
        )
        assert customer.status_code == 201, customer.text
        customer_id = customer.json()["id"]
        assert customer.json()["code"].startswith("CUS-")

        duplicate = await client.post(
            "/api/v1/customers",
            json={
                "name": "walk-in customer",
                "email": "other@example.com",
                "phone": "+971500000011",
            },
            headers=headers,
        )
        assert duplicate.status_code == 409

        unit = await client.post(
            "/api/v1/product-units",
            json={"name": "Piece", "code": "EA", "decimals": 0},
            headers=headers,
        )
        assert unit.status_code == 201
        product = await client.post(
            "/api/v1/products",
            json={
                "name": "Sale cable",
                "unit_id": unit.json()["id"],
                "selling_price": "21.00",
                "vat_code": "SR",
            },
            headers=headers,
        )
        assert product.status_code == 201

        quotation = await client.post(
            "/api/v1/sales-quotations",
            json={
                "customer_id": customer_id,
                "location_id": str(ids["location_a"]),
                "quotation_date": "2026-12-26",
                "prices_include_tax": True,
                "items": [
                    {
                        "product_id": product.json()["id"],
                        "quantity": "2",
                        "unit_price": "21.00",
                        "discount_percent": "10",
                    }
                ],
            },
            headers=headers,
        )
        assert quotation.status_code == 201
        assert quotation.json()["number"].startswith("QT-")
        assert quotation.json()["grand_total"] == "37.80"
        quotation_id = quotation.json()["id"]

        sent = await client.post(
            f"/api/v1/sales-quotations/{quotation_id}/status",
            json={"status": "sent"},
            headers=headers,
        )
        assert sent.status_code == 200

        accepted = await client.post(
            f"/api/v1/sales-quotations/{quotation_id}/status",
            json={"status": "accepted"},
            headers=headers,
        )
        assert accepted.status_code == 200
        assert accepted.json()["status"] == "accepted"

        converted = await client.post(
            f"/api/v1/sales-quotations/{quotation_id}/convert-to-order",
            headers=headers,
        )
        assert converted.status_code == 200
        assert converted.json()["number"].startswith("SO-")

        repeated = await client.post(
            f"/api/v1/sales-quotations/{quotation_id}/convert-to-order",
            headers=headers,
        )
        assert repeated.status_code == 200
        assert repeated.json()["order_id"] == converted.json()["order_id"]

        sales_order = await client.post(
            "/api/v1/sales-orders",
            json={
                "customer_id": customer_id,
                "location_id": str(ids["location_a"]),
                "order_date": "2026-12-26",
                "prices_include_tax": False,
                "items": [
                    {
                        "product_id": product.json()["id"],
                        "quantity": "1",
                        "unit_price": "100.00",
                        "discount_percent": "0",
                    }
                ],
            },
            headers=headers,
        )
        assert sales_order.status_code == 201
        assert sales_order.json()["grand_total"] == "105.00"

        empty_update = await client.patch(
            f"/api/v1/sales-quotations/{quotation_id}",
            json={"items": []},
            headers=headers,
        )
        assert empty_update.status_code == 422


@pytest.mark.anyio
async def test_inactive_account_cannot_log_in(api_state) -> None:
    app, ids = api_state
    with app.state.session_factory() as session:
        user = session.get(UserAccount, ids["owner"])
        assert user is not None
        user.account_status = "disabled"
        session.commit()

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.post(
            "/api/v1/auth/login",
            json={
                "tenant_code": "tenant-a",
                "user_identifier": "owner",
                "password": PASSWORD,
            },
            headers={"Origin": ORIGIN},
        )
        assert response.status_code == 401
        assert response.json() == {"detail": "Invalid credentials"}
