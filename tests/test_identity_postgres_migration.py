import asyncio
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from alembic.config import Config
from db_test_settings import get_test_database_url
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine, func, inspect, select, text
from sqlalchemy.engine import make_url

from alembic import command
from pos_api.config import Settings, get_settings
from pos_api.db.models import (
    BUILT_IN_ROLES,
    Employee,
    SecurityAuditEvent,
    Tenant,
    TenantMembership,
    UserAccount,
)
from pos_api.main import create_app
from pos_api.services.security import hash_password

TEST_DATABASE_URL = get_test_database_url()
PHASE2_TABLES = {
    "tenant",
    "user_account",
    "tenant_membership",
    "system_role",
    "business_location",
    "membership_location",
    "auth_session",
    "identity_token",
    "security_audit_event",
}
COMPANY_PROFILE_COLUMNS = {
    "name_ar",
    "contact_email",
    "contact_phone",
    "registered_address",
    "vat_trn",
    "vat_registered",
    "emirate",
    "jurisdiction",
    "business_type",
}
PHASE6_TABLES = {
    "sales_delivery",
    "sales_delivery_line",
    "sales_invoice",
    "sales_invoice_line",
    "sales_invoice_delivery",
}
ACCOUNTING_TABLES = {
    "accounting_account",
    "accounting_period",
    "journal_entry",
    "journal_entry_line",
}
RECEIPT_TABLES = {
    "customer_receipt",
    "customer_receipt_allocation",
}
HR_TABLES = {"hr_department", "hr_designation", "hr_employee"}
EMPLOYEE_LIFECYCLE_COLUMNS = {"status", "leaving_date", "leaving_reason"}
EMPLOYEE_HISTORY_COLUMNS = {"target_employee_id", "details"}
pytestmark = pytest.mark.skipif(
    not TEST_DATABASE_URL,
    reason="Set TEST_DATABASE_URL to the approved disposable PostgreSQL database.",
)


def test_postgres_migration_and_employee_lifecycle_api(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    if TEST_DATABASE_URL is None:
        pytest.skip("TEST_DATABASE_URL is not configured.")
    if not (make_url(TEST_DATABASE_URL).database or "").endswith("_test"):
        pytest.fail("TEST_DATABASE_URL must target a database whose name ends with '_test'.")

    schema_name = f"pos_migration_test_{uuid4().hex}"
    root_engine = create_engine(TEST_DATABASE_URL)
    test_engine = None
    with root_engine.begin() as connection:
        connection.execute(text(f'CREATE SCHEMA "{schema_name}"'))

    monkeypatch.setenv("DATABASE_URL", TEST_DATABASE_URL)
    monkeypatch.setenv("PGOPTIONS", f"-c search_path={schema_name}")
    get_settings.cache_clear()
    backend_root = Path(__file__).resolve().parents[1]
    alembic_config = Config(str(backend_root / "alembic.ini"))
    employee_app = None
    try:
        command.upgrade(alembic_config, "head")
        test_engine = create_engine(TEST_DATABASE_URL)
        inspector = inspect(test_engine)
        assert PHASE2_TABLES.issubset(inspector.get_table_names())
        assert COMPANY_PROFILE_COLUMNS.issubset(
            {column["name"] for column in inspector.get_columns("tenant")}
        )
        assert {
            "name_ar",
            "contact_email",
            "contact_phone",
            "address",
            "address_ar",
            "emirate",
        }.issubset(
            {
                column["name"]
                for column in inspector.get_columns("business_location")
            }
        )
        assert "ck_business_location_type" in {
            constraint["name"]
            for constraint in inspector.get_check_constraints("business_location")
        }
        assert "ck_business_location_emirate" in {
            constraint["name"]
            for constraint in inspector.get_check_constraints("business_location")
        }
        assert {
            "ck_tenant_vat_trn_length",
            "ck_tenant_emirate",
            "ck_tenant_jurisdiction",
            "ck_tenant_business_type",
        }.issubset(
            {
                constraint["name"]
                for constraint in inspector.get_check_constraints("tenant")
            }
        )
        assert "ck_tenant_membership_builtin_role" in {
            constraint["name"]
            for constraint in inspector.get_check_constraints("tenant_membership")
        }
        assert PHASE6_TABLES.issubset(inspector.get_table_names())
        assert "ck_sales_delivery_status" in {
            constraint["name"]
            for constraint in inspector.get_check_constraints("sales_delivery")
        }
        assert "ck_sales_invoice_status" in {
            constraint["name"]
            for constraint in inspector.get_check_constraints("sales_invoice")
        }
        assert ACCOUNTING_TABLES.issubset(inspector.get_table_names())
        assert RECEIPT_TABLES.issubset(inspector.get_table_names())
        assert HR_TABLES.issubset(inspector.get_table_names())
        assert EMPLOYEE_LIFECYCLE_COLUMNS.issubset(
            {column["name"] for column in inspector.get_columns("hr_employee")}
        )
        assert EMPLOYEE_HISTORY_COLUMNS.issubset(
            {column["name"] for column in inspector.get_columns("security_audit_event")}
        )
        assert "ck_hr_employee_status" in {
            constraint["name"]
            for constraint in inspector.get_check_constraints("hr_employee")
        }
        assert "ix_hr_employee_tenant_status" in {
            index["name"] for index in inspector.get_indexes("hr_employee")
        }
        assert "ix_security_audit_employee_history" in {
            index["name"] for index in inspector.get_indexes("security_audit_event")
        }
        employee_history_fk = next(
            constraint
            for constraint in inspector.get_foreign_keys("security_audit_event")
            if constraint["constrained_columns"] == ["tenant_id", "target_employee_id"]
        )
        assert employee_history_fk["referred_table"] == "hr_employee"
        assert employee_history_fk["referred_columns"] == ["tenant_id", "id"]
        assert "uq_tenant_membership_user_identifier_ci" in {
            index["name"] for index in inspector.get_indexes("tenant_membership")
        }
        assert "uq_tenant_code_ci" in {index["name"] for index in inspector.get_indexes("tenant")}
        assert "uq_business_location_tenant_code_ci" in {
            index["name"] for index in inspector.get_indexes("business_location")
        }
        session_location_fk = next(
            constraint
            for constraint in inspector.get_foreign_keys("auth_session")
            if constraint["constrained_columns"] == ["tenant_id", "current_location_id"]
        )
        assert session_location_fk["referred_table"] == "business_location"
        assert session_location_fk["referred_columns"] == ["tenant_id", "id"]
        with test_engine.connect() as connection:
            role_names = set(
                connection.execute(text("SELECT name FROM system_role")).scalars().all()
            )
        assert role_names == {name for _, name in BUILT_IN_ROLES}

        origin = "http://localhost:5173"
        employee_app = create_app(
            Settings(
                database_url=TEST_DATABASE_URL,
                cors_origins=[origin],
                session_cookie_secure=False,
            )
        )
        with employee_app.state.session_factory() as session:
            tenant = Tenant(name="Lifecycle test tenant", code="lifecycle-test")
            owner = UserAccount(
                name="Lifecycle test owner",
                email="lifecycle-owner@example.test",
                password_hash=hash_password("test-only-password"),
                account_status="active",
            )
            session.add_all([tenant, owner])
            session.flush()
            session.add(
                TenantMembership(
                    tenant_id=tenant.id,
                    user_id=owner.id,
                    user_identifier="owner",
                    role_code="owner",
                    membership_status="active",
                )
            )
            session.commit()

        employee_ids: list[UUID] = []

        async def verify_employee_api() -> None:
            async with AsyncClient(
                transport=ASGITransport(app=employee_app),
                base_url="http://test",
            ) as client:
                login_response = await client.post(
                    "/api/v1/auth/login",
                    json={
                        "tenant_code": "lifecycle-test",
                        "user_identifier": "owner",
                        "password": "test-only-password",
                    },
                    headers={"Origin": origin},
                )
                assert login_response.status_code == 200, login_response.text
                csrf = client.cookies.get("pos_csrf", "")
                headers = {"Origin": origin, "X-CSRF-Token": csrf}

                created = await client.post(
                    "/api/v1/employees",
                    json={"full_name": "PostgreSQL lifecycle employee"},
                    headers=headers,
                )
                assert created.status_code == 201, created.text
                employee_id = UUID(created.json()["id"])
                employee_ids.append(employee_id)
                assert created.json()["status"] == "Joining"

                joined = await client.post(
                    f"/api/v1/employees/{employee_id}/mark-as-joined",
                    json={"first_working_day": "2026-12-30"},
                    headers=headers,
                )
                assert joined.status_code == 200, joined.text
                assert joined.json()["status"] == "Active"

                left_from_active = await client.post(
                    f"/api/v1/employees/{employee_id}/record-leaving",
                    json={
                        "last_working_day": "2026-12-31",
                        "reason": "End-to-end test",
                    },
                    headers=headers,
                )
                assert left_from_active.status_code == 200, left_from_active.text
                assert left_from_active.json()["status"] == "Left"

                joining_employee = await client.post(
                    "/api/v1/employees",
                    json={"full_name": "PostgreSQL joining-to-left employee"},
                    headers=headers,
                )
                assert joining_employee.status_code == 201, joining_employee.text
                joining_employee_id = UUID(joining_employee.json()["id"])
                employee_ids.append(joining_employee_id)
                left_from_joining = await client.post(
                    f"/api/v1/employees/{joining_employee_id}/record-leaving",
                    json={
                        "last_working_day": "2026-12-31",
                        "reason": "End-to-end test",
                    },
                    headers=headers,
                )
                assert left_from_joining.status_code == 200, left_from_joining.text
                assert left_from_joining.json()["status"] == "Left"

                for filter_name, expected_total in (
                    ("LEFT", 2),
                    ("ACTIVE", 0),
                    ("ONBOARDING", 0),
                    ("current", 0),
                    ("all", 2),
                ):
                    filtered = await client.get(
                        "/api/v1/employees",
                        params={"show": filter_name},
                    )
                    assert filtered.status_code == 200, filtered.text
                    assert filtered.json()["total"] == expected_total

                history = await client.get(
                    f"/api/v1/employees/{employee_id}/history"
                )
                assert history.status_code == 200, history.text
                assert {
                    item["event_type"] for item in history.json()["items"]
                } == {
                    "employee.create",
                    "employee.joined",
                    "employee.left",
                }

        asyncio.run(verify_employee_api())
        with employee_app.state.session_factory() as session:
            persisted_employees = session.scalars(
                select(Employee).where(Employee.id.in_(employee_ids))
            ).all()
            assert len(persisted_employees) == 2
            assert {employee.status for employee in persisted_employees} == {"Left"}
            assert {employee.leaving_reason for employee in persisted_employees} == {
                "End-to-end test"
            }
            assert session.scalar(
                select(func.count())
                .select_from(SecurityAuditEvent)
                .where(SecurityAuditEvent.target_employee_id.in_(employee_ids))
            ) == 5
        employee_app.state.database_engine.dispose()
        employee_app = None

        command.downgrade(alembic_config, "e8a7f430c21d")
        previous_revision_inspector = inspect(test_engine)
        assert PHASE2_TABLES.issubset(previous_revision_inspector.get_table_names())
        assert EMPLOYEE_LIFECYCLE_COLUMNS.isdisjoint(
            {
                column["name"]
                for column in previous_revision_inspector.get_columns("hr_employee")
            }
        )
        assert EMPLOYEE_HISTORY_COLUMNS.isdisjoint(
            {
                column["name"]
                for column in previous_revision_inspector.get_columns(
                    "security_audit_event"
                )
            }
        )
        assert "ck_hr_employee_status" not in {
            constraint["name"]
            for constraint in previous_revision_inspector.get_check_constraints(
                "hr_employee"
            )
        }
        assert "ix_hr_employee_tenant_status" not in {
            index["name"]
            for index in previous_revision_inspector.get_indexes("hr_employee")
        }
        assert "ix_security_audit_employee_history" not in {
            index["name"]
            for index in previous_revision_inspector.get_indexes(
                "security_audit_event"
            )
        }
        command.upgrade(alembic_config, "head")
        reupgraded_inspector = inspect(test_engine)
        assert EMPLOYEE_LIFECYCLE_COLUMNS.issubset(
            {
                column["name"]
                for column in reupgraded_inspector.get_columns("hr_employee")
            }
        )
        assert EMPLOYEE_HISTORY_COLUMNS.issubset(
            {
                column["name"]
                for column in reupgraded_inspector.get_columns(
                    "security_audit_event"
                )
            }
        )

        command.downgrade(alembic_config, "base")
        assert not PHASE2_TABLES.intersection(inspect(test_engine).get_table_names())
    finally:
        if employee_app is not None:
            employee_app.state.database_engine.dispose()
        if test_engine is not None:
            test_engine.dispose()
        with root_engine.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema_name}" CASCADE'))
        root_engine.dispose()
        get_settings.cache_clear()
