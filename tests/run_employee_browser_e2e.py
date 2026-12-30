from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from uuid import uuid4

from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from alembic import command

BACKEND_ROOT = Path(__file__).resolve().parents[1]
FRONTEND_ROOT = BACKEND_ROOT.parent / "pos-fe"


def add_project_import_paths() -> None:
    for path in (BACKEND_ROOT / "src", BACKEND_ROOT / "tests"):
        resolved = str(path)
        if resolved not in sys.path:
            sys.path.insert(0, resolved)


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def wait_for_service(url: str, process: subprocess.Popen[bytes], label: str) -> None:
    deadline = time.monotonic() + 45
    last_error: Exception | None = None
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"{label} exited with code {process.returncode}")
        try:
            with urllib.request.urlopen(url, timeout=1):
                return
        except (OSError, urllib.error.URLError) as error:
            last_error = error
            time.sleep(0.25)
    raise RuntimeError(f"{label} did not become ready: {last_error}")


def seed_test_data(database_url: str, run_id: str, password: str) -> dict[str, str]:
    add_project_import_paths()
    from pos_api.db.models import (
        BusinessLocation,
        Employee,
        MembershipLocation,
        Tenant,
        TenantMembership,
        UserAccount,
    )
    from pos_api.db.session import create_session_factory
    from pos_api.services.security import hash_password

    engine = create_engine(database_url, pool_pre_ping=True)
    factory = create_session_factory(engine)
    tenant_code = f"employee-e2e-{run_id}"
    try:
        with factory() as session:
            tenant = Tenant(name="Employee E2E Test Tenant", code=tenant_code)
            other_tenant = Tenant(name="Employee E2E Other Tenant", code=f"{tenant_code}-other")
            owner = UserAccount(
                name="E2E Owner",
                email=f"owner-{run_id}@example.test",
                password_hash=hash_password(password),
                account_status="active",
            )
            hr_manager = UserAccount(
                name="E2E HR Manager",
                email=f"hr-{run_id}@example.test",
                password_hash=hash_password(password),
                account_status="active",
            )
            cashier = UserAccount(
                name="E2E Cashier",
                email=f"cashier-{run_id}@example.test",
                password_hash=hash_password(password),
                account_status="active",
            )
            other_owner = UserAccount(
                name="E2E Other Tenant Owner",
                email=f"other-owner-{run_id}@example.test",
                password_hash=hash_password(password),
                account_status="active",
            )
            session.add_all([tenant, other_tenant, owner, hr_manager, cashier, other_owner])
            session.flush()

            visible_location = BusinessLocation(
                tenant_id=tenant.id,
                name="E2E Visible Location",
                location_type="store",
                active=True,
            )
            hidden_location = BusinessLocation(
                tenant_id=tenant.id,
                name="E2E Hidden Location",
                location_type="warehouse",
                active=True,
            )
            other_location = BusinessLocation(
                tenant_id=other_tenant.id,
                name="E2E Other Tenant Location",
                location_type="store",
                active=True,
            )
            session.add_all([visible_location, hidden_location, other_location])
            session.flush()
            session.add_all(
                [
                    TenantMembership(
                        tenant_id=tenant.id,
                        user_id=owner.id,
                        user_identifier="owner",
                        role_code="owner",
                        membership_status="active",
                    ),
                    TenantMembership(
                        tenant_id=tenant.id,
                        user_id=hr_manager.id,
                        user_identifier="hr.scope",
                        role_code="hr_manager",
                        membership_status="active",
                    ),
                    TenantMembership(
                        tenant_id=tenant.id,
                        user_id=cashier.id,
                        user_identifier="cashier",
                        role_code="cashier",
                        membership_status="active",
                    ),
                    TenantMembership(
                        tenant_id=other_tenant.id,
                        user_id=other_owner.id,
                        user_identifier="owner",
                        role_code="owner",
                        membership_status="active",
                    ),
                ]
            )
            session.flush()
            session.add(
                MembershipLocation(
                    tenant_id=tenant.id,
                    user_id=hr_manager.id,
                    location_id=visible_location.id,
                )
            )
            session.flush()

            visible_employee = Employee(
                tenant_id=tenant.id,
                full_name="E2E visible-scope employee",
                work_location_id=visible_location.id,
                status="Joining",
            )
            hidden_employee = Employee(
                tenant_id=tenant.id,
                full_name="E2E hidden-scope employee",
                work_location_id=hidden_location.id,
                status="Joining",
            )
            other_employee = Employee(
                tenant_id=other_tenant.id,
                full_name="E2E other-tenant employee",
                work_location_id=other_location.id,
                status="Joining",
            )
            session.add_all([visible_employee, hidden_employee, other_employee])
            session.commit()
            return {
                "tenant_code": tenant_code,
                "owner_user": "owner",
                "hr_user": "hr.scope",
                "cashier_user": "cashier",
                "visible_location": visible_location.name,
                "hidden_location": hidden_location.name,
                "hidden_employee_id": str(hidden_employee.id),
                "other_employee_id": str(other_employee.id),
            }
    finally:
        engine.dispose()


def stop_process(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)


def run() -> int:
    add_project_import_paths()
    from db_test_settings import get_test_database_url

    database_url = get_test_database_url()
    if database_url is None:
        raise RuntimeError("Set TEST_DATABASE_URL to the approved disposable PostgreSQL database.")
    if (make_url(database_url).database or "") != "pos_app_test":
        raise RuntimeError(
            "Refusing browser E2E: TEST_DATABASE_URL must target pos_app_test."
        )

    original_environment = os.environ.copy()
    root_engine = create_engine(database_url, connect_args={"connect_timeout": 5})
    schema_name = f"pos_employee_e2e_{uuid4().hex}"
    schema_created = False
    processes: list[subprocess.Popen[bytes]] = []
    run_id = uuid4().hex[:10]
    password = "e2e-only-password"

    try:
        with root_engine.begin() as connection:
            if connection.execute(text("SELECT current_database()")).scalar_one() != "pos_app_test":
                raise RuntimeError("Refusing database changes outside pos_app_test.")
            connection.execute(text(f'CREATE SCHEMA "{schema_name}"'))
            schema_created = True

        root_engine.dispose()
        os.environ.update(
            {
                "DATABASE_URL": database_url,
                "PGOPTIONS": f"-c search_path={schema_name}",
                "SESSION_COOKIE_SECURE": "false",
            }
        )
        alembic_config = Config(str(BACKEND_ROOT / "alembic.ini"))
        command.upgrade(alembic_config, "head")
        command.downgrade(alembic_config, "e8a7f430c21d")
        command.upgrade(alembic_config, "head")

        with root_engine.connect() as connection:
            database_name, current_schema = connection.execute(
                text("SELECT current_database(), current_schema()")
            ).one()
            if database_name != "pos_app_test" or current_schema != schema_name:
                raise RuntimeError("Alembic did not use the isolated pos_app_test schema.")

        seeded = seed_test_data(database_url, run_id, password)
        api_port = available_port()
        web_port = available_port()
        api_url = f"http://127.0.0.1:{api_port}"
        web_url = f"http://127.0.0.1:{web_port}"
        node = shutil.which("node")
        if node is None:
            raise RuntimeError("Node.js is required to run the browser E2E suite.")
        vite_cli = FRONTEND_ROOT / "node_modules" / "vite" / "bin" / "vite.js"
        playwright_cli = FRONTEND_ROOT / "node_modules" / "@playwright" / "test" / "cli.js"
        if not vite_cli.is_file() or not playwright_cli.is_file():
            raise RuntimeError("Install frontend dependencies, including @playwright/test, first.")

        environment = os.environ.copy()
        environment.update(
            {
                "DATABASE_URL": database_url,
                "PGOPTIONS": f"-c search_path={schema_name}",
                "CORS_ORIGINS": json.dumps([web_url]),
                "SESSION_COOKIE_SECURE": "false",
                "PYTHONPATH": str(BACKEND_ROOT / "src"),
                "VITE_API_BASE_URL": api_url,
                "POS_E2E_BASE_URL": web_url,
                "POS_E2E_RUN_ID": run_id,
                "POS_E2E_PASSWORD": password,
                "POS_E2E_TENANT_CODE": seeded["tenant_code"],
                "POS_E2E_OWNER_USER": seeded["owner_user"],
                "POS_E2E_HR_USER": seeded["hr_user"],
                "POS_E2E_CASHIER_USER": seeded["cashier_user"],
                "POS_E2E_VISIBLE_LOCATION": seeded["visible_location"],
                "POS_E2E_HIDDEN_LOCATION": seeded["hidden_location"],
                "POS_E2E_HIDDEN_EMPLOYEE_ID": seeded["hidden_employee_id"],
                "POS_E2E_OTHER_TENANT_EMPLOYEE_ID": seeded["other_employee_id"],
            }
        )
        os.environ["CORS_ORIGINS"] = json.dumps([web_url])

        with tempfile.TemporaryDirectory(prefix="pos-employee-e2e-") as log_directory:
            with (
                (Path(log_directory) / "backend.log").open("w+", encoding="utf-8") as backend_log,
                (Path(log_directory) / "frontend.log").open(
                    "w+", encoding="utf-8"
                ) as frontend_log,
            ):
                try:
                    backend = subprocess.Popen(
                        [
                            sys.executable,
                            "-m",
                            "uvicorn",
                            "pos_api.main:app",
                            "--host",
                            "127.0.0.1",
                            "--port",
                            str(api_port),
                        ],
                        cwd=BACKEND_ROOT,
                        env=environment,
                        stdin=subprocess.DEVNULL,
                        stdout=backend_log,
                        stderr=subprocess.STDOUT,
                    )
                    processes.append(backend)
                    frontend = subprocess.Popen(
                        [
                            node,
                            str(vite_cli),
                            "--host",
                            "127.0.0.1",
                            "--port",
                            str(web_port),
                            "--strictPort",
                            "--bypass-lock",
                        ],
                        cwd=FRONTEND_ROOT,
                        env=environment,
                        stdin=subprocess.DEVNULL,
                        stdout=frontend_log,
                        stderr=subprocess.STDOUT,
                    )
                    processes.append(frontend)
                    wait_for_service(f"{api_url}/api/v1/health", backend, "FastAPI")
                    wait_for_service(web_url, frontend, "Vite")
                    return subprocess.run(
                        [node, str(playwright_cli), "test"],
                        cwd=FRONTEND_ROOT,
                        env=environment,
                        check=False,
                    ).returncode
                except Exception:
                    for label, stream in (("FastAPI", backend_log), ("Vite", frontend_log)):
                        stream.flush()
                        stream.seek(0)
                        print(f"--- {label} startup log ---", file=sys.stderr)
                        print(stream.read(), file=sys.stderr)
                    raise
                finally:
                    for process in reversed(processes):
                        stop_process(process)
    finally:
        root_engine.dispose()
        if schema_created:
            cleanup_engine = create_engine(database_url, connect_args={"connect_timeout": 5})
            try:
                with cleanup_engine.begin() as connection:
                    database_name = connection.execute(
                        text("SELECT current_database()")
                    ).scalar_one()
                    if database_name != "pos_app_test":
                        raise RuntimeError("Refusing to drop the E2E schema outside pos_app_test.")
                    connection.execute(text(f'DROP SCHEMA "{schema_name}" CASCADE'))
            finally:
                cleanup_engine.dispose()
        os.environ.clear()
        os.environ.update(original_environment)


if __name__ == "__main__":
    raise SystemExit(run())
