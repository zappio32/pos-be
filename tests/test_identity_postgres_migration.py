from pathlib import Path
from uuid import uuid4

import pytest
from alembic.config import Config
from db_test_settings import get_test_database_url
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

from alembic import command
from pos_api.config import get_settings
from pos_api.db.models import BUILT_IN_ROLES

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
pytestmark = pytest.mark.skipif(
    not TEST_DATABASE_URL,
    reason="Set TEST_DATABASE_URL to the approved disposable PostgreSQL database.",
)


def test_identity_migration_creates_expected_schema_and_builtin_role_catalog(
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

        command.downgrade(alembic_config, "base")
        assert not PHASE2_TABLES.intersection(inspect(test_engine).get_table_names())
    finally:
        if test_engine is not None:
            test_engine.dispose()
        with root_engine.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema_name}" CASCADE'))
        root_engine.dispose()
        get_settings.cache_clear()
