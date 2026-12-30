from collections.abc import Iterator
from uuid import UUID

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.pool import StaticPool

from pos_api.config import Settings
from pos_api.db.base import Base
from pos_api.db.models import (
    BUILT_IN_ROLES,
    BusinessLocation,
    Employee,
    HRDepartment,
    HRDesignation,
    MembershipLocation,
    SecurityAuditEvent,
    SystemRole,
    Tenant,
    TenantMembership,
    UserAccount,
)
from pos_api.db.session import create_session_factory
from pos_api.main import create_app
from pos_api.services.security import hash_password

ORIGIN = "http://localhost:5173"
PASSWORD = "correct horse battery staple"


@pytest.fixture
def api_state() -> Iterator[tuple[object, dict[str, UUID]]]:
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
        owner_a = UserAccount(
            name="Tenant A Owner",
            email="owner-a@example.test",
            password_hash=hash_password(PASSWORD),
            account_status="active",
        )
        hr_user = UserAccount(
            name="Tenant A HR",
            email="hr@example.test",
            password_hash=hash_password(PASSWORD),
            account_status="active",
        )
        cashier = UserAccount(
            name="Tenant A Cashier",
            email="cashier@example.test",
            password_hash=hash_password(PASSWORD),
            account_status="active",
        )
        owner_b = UserAccount(
            name="Tenant B Owner",
            email="owner-b@example.test",
            password_hash=hash_password(PASSWORD),
            account_status="active",
        )
        session.add_all([tenant_a, tenant_b, owner_a, hr_user, cashier, owner_b])
        session.flush()

        location_a = BusinessLocation(
            tenant_id=tenant_a.id,
            name="Main store",
            location_type="store",
            active=True,
        )
        other_location_a = BusinessLocation(
            tenant_id=tenant_a.id,
            name="Warehouse",
            location_type="warehouse",
            active=True,
        )
        location_b = BusinessLocation(
            tenant_id=tenant_b.id,
            name="Other tenant store",
            location_type="store",
            active=True,
        )
        department_a = HRDepartment(tenant_id=tenant_a.id, name="Operations")
        department_b = HRDepartment(tenant_id=tenant_b.id, name="Other tenant department")
        designation_a = HRDesignation(tenant_id=tenant_a.id, name="Manager")
        session.add_all(
            [
                location_a,
                other_location_a,
                location_b,
                department_a,
                department_b,
                designation_a,
                TenantMembership(
                    tenant_id=tenant_a.id,
                    user_id=owner_a.id,
                    user_identifier="owner",
                    role_code="owner",
                    membership_status="active",
                ),
                TenantMembership(
                    tenant_id=tenant_a.id,
                    user_id=hr_user.id,
                    user_identifier="hr.manager",
                    role_code="hr_manager",
                    membership_status="active",
                ),
                TenantMembership(
                    tenant_id=tenant_a.id,
                    user_id=cashier.id,
                    user_identifier="cashier",
                    role_code="cashier",
                    membership_status="active",
                ),
                TenantMembership(
                    tenant_id=tenant_b.id,
                    user_id=owner_b.id,
                    user_identifier="owner",
                    role_code="owner",
                    membership_status="active",
                ),
            ]
        )
        session.flush()
        session.add(
            MembershipLocation(
                tenant_id=tenant_a.id,
                user_id=hr_user.id,
                location_id=location_a.id,
            )
        )
        session.commit()
        ids = {
            "tenant_a": tenant_a.id,
            "tenant_b": tenant_b.id,
            "owner_a": owner_a.id,
            "hr_user": hr_user.id,
            "cashier": cashier.id,
            "owner_b": owner_b.id,
            "location_a": location_a.id,
            "other_location_a": other_location_a.id,
            "location_b": location_b.id,
            "department_a": department_a.id,
            "department_b": department_b.id,
            "designation_a": designation_a.id,
        }

    yield app, ids
    engine.dispose()


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def login(client: AsyncClient, *, tenant: str, user: str) -> str:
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
    return client.cookies.get("pos_csrf", "")


@pytest.mark.anyio
async def test_employee_creation_retrieval_and_duplicate_name_behavior(api_state) -> None:
    app, ids = api_state
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        csrf = await login(client, tenant="tenant-a", user="owner")
        body = {
            "full_name": "Jordan Lee",
            "login_user_id": str(ids["owner_a"]),
            "work_location_id": str(ids["location_a"]),
            "department_id": str(ids["department_a"]),
            "designation_id": str(ids["designation_a"]),
            "joining_date": "2026-12-01",
            "work_email": "jordan@example.com",
        }
        response = await client.post(
            "/api/v1/employees",
            json=body,
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert response.status_code == 201, response.text
        employee_id = response.json()["id"]
        assert response.json()["full_name"] == "Jordan Lee"
        assert response.json()["status"] == "Joining"
        assert "iban" not in response.json()
        assert "bank_routing_code" not in response.json()

        details = await client.get(f"/api/v1/employees/{employee_id}")
        assert details.status_code == 200
        assert details.json()["full_name"] == "Jordan Lee"
        assert details.json()["designation_name"] == "Manager"
        assert details.json()["department_name"] == "Operations"
        assert details.json()["work_location_name"] == "Main store"
        assert "iban" not in details.json()
        assert "bank_routing_code" not in details.json()

        duplicate = await client.post(
            "/api/v1/employees",
            json={"full_name": "Jordan Lee"},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert duplicate.status_code == 201

        listed = await client.get("/api/v1/employees")
        assert listed.status_code == 200
        assert listed.json()["total"] == 2
        assert {item["full_name"] for item in listed.json()["items"]} == {"Jordan Lee"}
        filtered_by_reference_query = await client.get("/api/v1/employees", params={"q": "Jordan"})
        assert filtered_by_reference_query.status_code == 200
        assert filtered_by_reference_query.json()["total"] == 2
        filtered_by_legacy_query = await client.get(
            "/api/v1/employees",
            params={"search": "Jordan"},
        )
        assert filtered_by_legacy_query.status_code == 200
        assert filtered_by_legacy_query.json()["total"] == 2
        onboarding_filter = await client.get(
            "/api/v1/employees",
            params={"show": "ONBOARDING"},
        )
        current_filter = await client.get(
            "/api/v1/employees",
            params={"show": "current"},
        )
        all_filter = await client.get("/api/v1/employees", params={"show": "all"})
        assert onboarding_filter.status_code == 200
        assert onboarding_filter.json()["total"] == 2
        assert current_filter.status_code == 200
        assert current_filter.json()["total"] == 2
        assert all_filter.status_code == 200
        assert all_filter.json()["total"] == 2
        persisted_summary = next(
            item for item in listed.json()["items"] if item["department_name"] is not None
        )
        assert persisted_summary["department_name"] == "Operations"
        assert persisted_summary["designation_name"] == "Manager"
        assert persisted_summary["work_location_name"] == "Main store"
        assert "iban" not in persisted_summary

    with app.state.session_factory() as session:
        persisted = session.get(Employee, UUID(employee_id))
        assert persisted is not None
        assert persisted.tenant_id == ids["tenant_a"]
        assert persisted.department_id == ids["department_a"]
        assert persisted.work_email == "jordan@example.com"
        assert session.scalar(select(func.count()).select_from(UserAccount)) == 4


@pytest.mark.anyio
async def test_employee_update_persists_changes_and_records_audit_event(api_state) -> None:
    app, ids = api_state
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        csrf = await login(client, tenant="tenant-a", user="owner")
        created = await client.post(
            "/api/v1/employees",
            json={
                "full_name": "Jordan Lee",
                "department_id": str(ids["department_a"]),
                "work_location_id": str(ids["location_a"]),
            },
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        employee_id = created.json()["id"]

        updated = await client.patch(
            f"/api/v1/employees/{employee_id}",
            json={"full_name": "Jordan Lee Updated", "mobile": "5550123"},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert updated.status_code == 200, updated.text
        assert updated.json()["full_name"] == "Jordan Lee Updated"

        details = await client.get(f"/api/v1/employees/{employee_id}")
        assert details.status_code == 200
        assert details.json()["full_name"] == "Jordan Lee Updated"
        assert details.json()["mobile"] == "5550123"
        assert details.json()["department_id"] == str(ids["department_a"])

    with app.state.session_factory() as session:
        persisted = session.get(Employee, UUID(employee_id))
        assert persisted is not None
        assert persisted.full_name == "Jordan Lee Updated"
        assert persisted.mobile == "5550123"
        success_event = session.scalar(
            select(SecurityAuditEvent).where(
                SecurityAuditEvent.action == "employee.update",
                SecurityAuditEvent.result == "success",
            )
        )
        assert success_event is not None


@pytest.mark.anyio
async def test_employee_update_rejects_invalid_relationships_and_null_name(api_state) -> None:
    app, ids = api_state
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        csrf = await login(client, tenant="tenant-a", user="owner")
        created = await client.post(
            "/api/v1/employees",
            json={"full_name": "Jordan Lee"},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        employee_id = created.json()["id"]

        wrong_department = await client.patch(
            f"/api/v1/employees/{employee_id}",
            json={"department_id": str(ids["department_b"])},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        null_name = await client.patch(
            f"/api/v1/employees/{employee_id}",
            json={"full_name": None},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        employee_number_update = await client.patch(
            f"/api/v1/employees/{employee_id}",
            json={"employee_number": "EMP-00002"},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        status_update = await client.patch(
            f"/api/v1/employees/{employee_id}",
            json={"status": "Left"},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert wrong_department.status_code == 422
        assert null_name.status_code == 422
        assert employee_number_update.status_code == 422
        assert status_update.status_code == 422


@pytest.mark.anyio
async def test_employee_detail_obeys_tenant_and_location_scope(api_state) -> None:
    app, ids = api_state
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as owner:
        owner_csrf = await login(owner, tenant="tenant-a", user="owner")
        created = await owner.post(
            "/api/v1/employees",
            json={
                "full_name": "Restricted Location Employee",
                "work_location_id": str(ids["other_location_a"]),
            },
            headers={"Origin": ORIGIN, "X-CSRF-Token": owner_csrf},
        )
        assert created.status_code == 201
        employee_id = created.json()["id"]

        assert (await owner.get(f"/api/v1/employees/{employee_id}")).status_code == 200

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as hr:
        csrf = await login(hr, tenant="tenant-a", user="hr.manager")
        outside_location = await hr.get(f"/api/v1/employees/{employee_id}")
        outside_location_history = await hr.get(
            f"/api/v1/employees/{employee_id}/history"
        )
        assert outside_location.status_code == 404
        assert outside_location_history.status_code == 404
        outside_location_update = await hr.patch(
            f"/api/v1/employees/{employee_id}",
            json={"full_name": "Should not update"},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        outside_location_leaving = await hr.post(
            f"/api/v1/employees/{employee_id}/record-leaving",
            json={"last_working_day": "2026-12-30", "reason": "Not in scope"},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert outside_location_update.status_code == 404
        assert outside_location_leaving.status_code == 404

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as other_tenant:
        other_csrf = await login(other_tenant, tenant="tenant-b", user="owner")
        other_tenant_response = await other_tenant.get(
            f"/api/v1/employees/{employee_id}"
        )
        other_tenant_history = await other_tenant.get(
            f"/api/v1/employees/{employee_id}/history"
        )
        assert other_tenant_response.status_code == 404
        assert other_tenant_history.status_code == 404
        other_tenant_update = await other_tenant.patch(
            f"/api/v1/employees/{employee_id}",
            json={"full_name": "Should not update"},
            headers={"Origin": ORIGIN, "X-CSRF-Token": other_csrf},
        )
        assert other_tenant_update.status_code == 404


@pytest.mark.anyio
async def test_employee_salary_fields_require_pay_permission(api_state) -> None:
    app, _ = api_state
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        csrf = await login(client, tenant="tenant-a", user="hr.manager")
        denied = await client.post(
            "/api/v1/employees",
            json={"full_name": "Salary Protected", "iban": "AE123456"},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert denied.status_code == 403
        assert denied.json()["detail"] == "Insufficient permission to manage salary payment details"

        created = await client.post(
            "/api/v1/employees",
            json={"full_name": "No Salary Details"},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert created.status_code == 201
        assert set(created.json()) == {
            "id",
            "full_name",
            "status",
            "created_at",
            "updated_at",
        }
        denied_update = await client.patch(
            f"/api/v1/employees/{created.json()['id']}",
            json={"iban": "AE123456"},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert denied_update.status_code == 403

    with app.state.session_factory() as session:
        assert session.scalar(
            select(func.count())
            .select_from(Employee)
            .where(Employee.full_name == "Salary Protected")
        ) == 0
        denied_event = session.scalar(
            select(SecurityAuditEvent).where(
                SecurityAuditEvent.action == "access.employees.pay",
                SecurityAuditEvent.result == "denied",
            )
        )
        assert denied_event is not None
        denied_update_event = session.scalar(
            select(SecurityAuditEvent).where(
                SecurityAuditEvent.action == "access.employees.pay",
                SecurityAuditEvent.result == "denied",
                SecurityAuditEvent.id != denied_event.id,
            )
        )
        assert denied_update_event is not None


@pytest.mark.anyio
async def test_employee_rejects_cross_tenant_references_and_invalid_routing_code(api_state) -> None:
    app, ids = api_state
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        csrf = await login(client, tenant="tenant-a", user="owner")
        wrong_department = await client.post(
            "/api/v1/employees",
            json={
                "full_name": "Invalid Department",
                "department_id": str(ids["department_b"]),
            },
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert wrong_department.status_code == 422

        wrong_location = await client.post(
            "/api/v1/employees",
            json={
                "full_name": "Invalid Location",
                "work_location_id": str(ids["location_b"]),
            },
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert wrong_location.status_code == 422

        wrong_login = await client.post(
            "/api/v1/employees",
            json={
                "full_name": "Invalid Login",
                "login_user_id": str(ids["owner_b"]),
            },
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert wrong_login.status_code == 422

        invalid_routing_code = await client.post(
            "/api/v1/employees",
            json={"full_name": "Invalid Routing", "bank_routing_code": "1234"},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert invalid_routing_code.status_code == 422

        missing_name = await client.post(
            "/api/v1/employees",
            json={},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert missing_name.status_code == 422


@pytest.mark.anyio
async def test_employee_routes_enforce_authentication_and_location_scope(api_state) -> None:
    app, ids = api_state
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        assert (await client.get("/api/v1/employees")).status_code == 401
        assert (
            await client.get(f"/api/v1/employees/{ids['owner_a']}")
        ).status_code == 401
        assert (
            await client.patch(
                f"/api/v1/employees/{ids['owner_a']}",
                json={"full_name": "Unauthorized"},
            )
        ).status_code == 401

        cashier_csrf = await login(client, tenant="tenant-a", user="cashier")
        assert (await client.get("/api/v1/employees")).status_code == 403
        assert (
            await client.get(f"/api/v1/employees/{ids['owner_a']}")
        ).status_code == 403
        denied_history = await client.get(
            f"/api/v1/employees/{ids['owner_a']}/history"
        )
        assert denied_history.status_code == 403
        denied_update = await client.patch(
            f"/api/v1/employees/{ids['owner_a']}",
            json={"full_name": "Unauthorized"},
            headers={"Origin": ORIGIN, "X-CSRF-Token": cashier_csrf},
        )
        assert denied_update.status_code == 403
        denied_create = await client.post(
            "/api/v1/employees",
            json={"full_name": "Unauthorized Employee"},
            headers={"Origin": ORIGIN, "X-CSRF-Token": cashier_csrf},
        )
        denied_lifecycle = await client.post(
            f"/api/v1/employees/{ids['owner_a']}/mark-as-joined",
            json={"first_working_day": "2026-12-30"},
            headers={"Origin": ORIGIN, "X-CSRF-Token": cashier_csrf},
        )
        assert denied_create.status_code == 403
        assert denied_lifecycle.status_code == 403

        csrf = await login(client, tenant="tenant-a", user="hr.manager")
        options = await client.get("/api/v1/employees/options")
        assert options.status_code == 200
        assert [item["id"] for item in options.json()["locations"]] == [
            str(ids["location_a"])
        ]

        outside_location = await client.post(
            "/api/v1/employees",
            json={
                "full_name": "Outside Location",
                "work_location_id": str(ids["other_location_a"]),
            },
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert outside_location.status_code == 403

        created = await client.post(
            "/api/v1/employees",
            json={"full_name": "HR Created Employee"},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert created.status_code == 201

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as other_client:
        await login(other_client, tenant="tenant-b", user="owner")
        response = await other_client.post(
            "/api/v1/employees",
            json={"full_name": "Tenant B Employee"},
            headers={
                "Origin": ORIGIN,
                "X-CSRF-Token": other_client.cookies.get("pos_csrf", ""),
            },
        )
        assert response.status_code == 201

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as tenant_a_client:
        await login(tenant_a_client, tenant="tenant-a", user="owner")
        listed = await tenant_a_client.get("/api/v1/employees")
        assert listed.status_code == 200
        assert {item["full_name"] for item in listed.json()["items"]} == {
            "HR Created Employee"
        }


@pytest.mark.anyio
async def test_employee_lifecycle_transitions_and_history_are_persisted(api_state) -> None:
    app, ids = api_state
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        csrf = await login(client, tenant="tenant-a", user="owner")
        created = await client.post(
            "/api/v1/employees",
            json={
                "full_name": "Lifecycle Employee",
                "login_user_id": str(ids["owner_a"]),
                "work_location_id": str(ids["location_a"]),
            },
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert created.status_code == 201
        employee_id = created.json()["id"]
        assert created.json()["status"] == "Joining"

        missing_join_date = await client.post(
            f"/api/v1/employees/{employee_id}/mark-as-joined",
            json={},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        invalid_join_date = await client.post(
            f"/api/v1/employees/{employee_id}/mark-as-joined",
            json={"first_working_day": "not-a-date"},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert missing_join_date.status_code == 422
        assert invalid_join_date.status_code == 422

        joined = await client.post(
            f"/api/v1/employees/{employee_id}/mark-as-joined",
            json={"first_working_day": "2026-12-30"},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert joined.status_code == 200, joined.text
        assert joined.json()["status"] == "Active"
        assert joined.json()["joining_date"] == "2026-12-30"

        duplicate_join = await client.post(
            f"/api/v1/employees/{employee_id}/mark-as-joined",
            json={"first_working_day": "2026-12-30"},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert duplicate_join.status_code == 409

        missing_reason = await client.post(
            f"/api/v1/employees/{employee_id}/record-leaving",
            json={"last_working_day": "2026-12-30"},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        blank_reason = await client.post(
            f"/api/v1/employees/{employee_id}/record-leaving",
            json={"last_working_day": "2026-12-30", "reason": "   "},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert missing_reason.status_code == 422
        assert blank_reason.status_code == 422

        left = await client.post(
            f"/api/v1/employees/{employee_id}/record-leaving",
            json={"last_working_day": "2026-12-31", "reason": "Resigned"},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert left.status_code == 200, left.text
        assert left.json()["status"] == "Left"
        assert left.json()["leaving_date"] == "2026-12-31"
        assert left.json()["leaving_reason"] == "Resigned"

        active_employee = await client.post(
            "/api/v1/employees",
            json={"full_name": "Active Employee"},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        joining_employee = await client.post(
            "/api/v1/employees",
            json={"full_name": "Joining Employee"},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert active_employee.status_code == 201
        assert joining_employee.status_code == 201
        joining_to_left_employee = await client.post(
            "/api/v1/employees",
            json={"full_name": "Joining to Left Employee"},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert joining_to_left_employee.status_code == 201
        marked_active = await client.post(
            f"/api/v1/employees/{active_employee.json()['id']}/mark-as-joined",
            json={"first_working_day": "2026-12-30"},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert marked_active.status_code == 200
        active_to_left = await client.post(
            f"/api/v1/employees/{active_employee.json()['id']}/record-leaving",
            json={"last_working_day": "2026-12-31", "reason": "Resigned"},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        joining_to_left = await client.post(
            f"/api/v1/employees/{joining_to_left_employee.json()['id']}/record-leaving",
            json={"last_working_day": "2026-12-31", "reason": "Offer withdrawn"},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert active_to_left.status_code == 200
        assert joining_to_left.status_code == 200
        assert active_to_left.json()["status"] == "Left"
        assert joining_to_left.json()["status"] == "Left"

        with app.state.session_factory() as session:
            session.add(
                Employee(
                    tenant_id=ids["tenant_a"],
                    full_name="Legacy Employee",
                )
            )
            session.commit()

        left_filter = await client.get("/api/v1/employees", params={"show": "LEFT"})
        active_filter = await client.get("/api/v1/employees", params={"show": "ACTIVE"})
        joining_filter = await client.get("/api/v1/employees", params={"show": "ONBOARDING"})
        current_filter = await client.get("/api/v1/employees", params={"show": "current"})
        all_filter = await client.get("/api/v1/employees", params={"show": "all"})
        assert left_filter.json()["total"] == 3
        assert active_filter.json()["total"] == 0
        assert joining_filter.json()["total"] == 1
        assert current_filter.json()["total"] == 2
        assert all_filter.json()["total"] == 5

        duplicate_leaving = await client.post(
            f"/api/v1/employees/{employee_id}/record-leaving",
            json={"last_working_day": "2026-12-31", "reason": "Again"},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert duplicate_leaving.status_code == 409
        history = await client.get(f"/api/v1/employees/{employee_id}/history")
        assert history.status_code == 200
        event_types = {event["event_type"] for event in history.json()["items"]}
        assert event_types == {
            "employee.create",
            "employee.login_linked",
            "employee.joined",
            "employee.left",
        }
        assert all(event["actor_name"] == "Tenant A Owner" for event in history.json()["items"])

    with app.state.session_factory() as session:
        persisted = session.get(Employee, UUID(employee_id))
        assert persisted is not None
        assert persisted.status == "Left"
        assert persisted.joining_date.isoformat() == "2026-12-30"
        assert persisted.leaving_date.isoformat() == "2026-12-31"
        assert persisted.leaving_reason == "Resigned"
        history_count = session.scalar(
            select(func.count())
            .select_from(SecurityAuditEvent)
            .where(SecurityAuditEvent.target_employee_id == UUID(employee_id))
        )
        assert history_count == 4


@pytest.mark.anyio
async def test_hr_analytics_requires_employee_read_permission(api_state) -> None:
    app, _ = api_state
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        unauthorized = await client.get("/api/v1/hr-analytics/headcount")
        assert unauthorized.status_code == 401

        csrf = await login(client, tenant="tenant-a", user="cashier")
        denied = await client.get(
            "/api/v1/hr-analytics/headcount",
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert denied.status_code == 403

        csrf = await login(client, tenant="tenant-a", user="hr.manager")
        allowed = await client.get(
            "/api/v1/hr-analytics/headcount",
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert allowed.status_code == 200
        assert allowed.json()["category"] == "headcount"


@pytest.mark.anyio
async def test_hr_source_module_crud_and_recruitment_analytics(api_state) -> None:
    app, ids = api_state
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        csrf = await login(client, tenant="tenant-a", user="hr.manager")
        requisition = await client.post(
            "/api/v1/hr/recruitment/requisitions",
            json={"title": "Sales Analyst", "people_needed": 2},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert requisition.status_code == 201, requisition.text
        requisition_id = requisition.json()["id"]

        candidate = await client.post(
            "/api/v1/hr/recruitment/candidates",
            json={"full_name": "Sam Candidate", "email": "sam@example.test"},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert candidate.status_code == 201, candidate.text
        candidate_id = candidate.json()["id"]

        application = await client.post(
            "/api/v1/hr/recruitment/applications",
            json={
                "requisition_id": requisition_id,
                "candidate_id": candidate_id,
                "applied_at": "2026-12-30",
                "status": "Applied",
            },
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert application.status_code == 201, application.text
        application_id = application.json()["id"]

        screening = await client.patch(
            f"/api/v1/hr/recruitment/applications/{application_id}",
            json={"status": "Screening"},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert screening.status_code == 200

        analytics = await client.get(
            "/api/v1/hr-analytics/recruitment",
            params={"from_date": "2026-12-01", "to_date": "2026-12-30"},
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert analytics.status_code == 200, analytics.text
        assert analytics.json()["available"] is True
        assert analytics.json()["kpis"][1]["value"] == 1

        deleted = await client.delete(
            f"/api/v1/hr/recruitment/requisitions/{requisition_id}",
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert deleted.status_code == 204


@pytest.mark.anyio
async def test_hr_source_module_crud_respects_location_scope(api_state) -> None:
    app, ids = api_state
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        owner_csrf = await login(client, tenant="tenant-a", user="owner")
        created = await client.post(
            "/api/v1/employees",
            json={
                "full_name": "Outside Analytics Employee",
                "work_location_id": str(ids["other_location_a"]),
            },
            headers={"Origin": ORIGIN, "X-CSRF-Token": owner_csrf},
        )
        assert created.status_code == 201
        outside_employee_id = created.json()["id"]

        csrf = await login(client, tenant="tenant-a", user="hr.manager")
        outside = await client.post(
            "/api/v1/hr/attendance",
            json={
                "employee_id": outside_employee_id,
                "attendance_date": "2026-12-30",
                "status": "Present",
            },
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        )
        assert outside.status_code == 403
