from datetime import date
from types import SimpleNamespace
from uuid import uuid4

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from pos_api.db.base import Base
from pos_api.db.models import Employee, Tenant
from pos_api.services.hr_analytics import get_hr_analytics


def test_employee_analytics_uses_tenant_scoped_employee_data() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    tenant_id = uuid4()
    other_tenant_id = uuid4()
    principal = SimpleNamespace(
        tenant=SimpleNamespace(id=tenant_id),
        user=SimpleNamespace(id=uuid4()),
        membership=SimpleNamespace(role_code="owner"),
    )
    with Session(engine) as session:
        session.add_all(
            [
                Tenant(id=tenant_id, name="Tenant A", code="tenant-a"),
                Tenant(id=other_tenant_id, name="Tenant B", code="tenant-b"),
            ]
        )
        session.flush()
        session.add_all(
            [
                Employee(
                    tenant_id=tenant_id,
                    full_name="Active Employee",
                    status="Active",
                    joining_date=date(2026, 1, 1),
                    gender="Female",
                    nationality="UAE",
                    date_of_birth=date(1990, 1, 1),
                ),
                Employee(
                    tenant_id=tenant_id,
                    full_name="Joining Employee",
                    status="Joining",
                    joining_date=date(2026, 12, 15),
                ),
                Employee(
                    tenant_id=tenant_id,
                    full_name="Left Employee",
                    status="Left",
                    joining_date=date(2025, 1, 1),
                    leaving_date=date(2026, 12, 20),
                    leaving_reason="Resigned",
                ),
                Employee(
                    tenant_id=other_tenant_id,
                    full_name="Other Tenant Employee",
                    status="Active",
                    joining_date=date(2026, 1, 1),
                    nationality="Jordan",
                ),
            ]
        )
        session.commit()

        headcount = get_hr_analytics(
            session,
            principal,
            "headcount",
            date(2026, 12, 1),
            date(2026, 12, 30),
            0,
            50,
            None,
            None,
            "date",
            "desc",
        )
        movement = get_hr_analytics(
            session,
            principal,
            "movement",
            date(2026, 12, 1),
            date(2026, 12, 30),
            0,
            50,
            None,
            None,
            "date",
            "desc",
        )
        nationality = get_hr_analytics(
            session,
            principal,
            "nationality",
            date(2026, 12, 1),
            date(2026, 12, 30),
            0,
            50,
            None,
            None,
            "nationality",
            "asc",
        )

    assert headcount.available is True
    assert headcount.kpis[0].value == 1
    assert headcount.kpis[1].value == 1
    assert headcount.kpis[2].value == 1
    assert [row.full_name for row in movement.rows] == ["Left Employee", "Joining Employee"]
    assert nationality.rows[0].full_name == "UAE"
    assert nationality.rows[0].details == {"employees": 1}


def test_supported_empty_analytics_category_returns_honest_empty_state() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    tenant_id = uuid4()
    principal = SimpleNamespace(
        tenant=SimpleNamespace(id=tenant_id),
        user=SimpleNamespace(id=uuid4()),
        membership=SimpleNamespace(role_code="owner"),
    )
    with Session(engine) as session:
        session.add(Tenant(id=tenant_id, name="Tenant A", code="tenant-a"))
        session.commit()
        response = get_hr_analytics(
            session,
            principal,
            "recruitment",
            date(2026, 12, 1),
            date(2026, 12, 30),
            0,
            50,
            None,
            None,
            "date",
            "desc",
        )

    assert response.available is True
    assert response.formula_status == "partial"
    assert response.rows == []
    assert response.message is not None


def test_all_remaining_hr_source_categories_return_real_empty_responses() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    tenant_id = uuid4()
    principal = SimpleNamespace(
        tenant=SimpleNamespace(id=tenant_id),
        user=SimpleNamespace(id=uuid4()),
        membership=SimpleNamespace(role_code="owner"),
    )
    with Session(engine) as session:
        session.add(Tenant(id=tenant_id, name="Tenant A", code="tenant-a"))
        session.commit()
        for category in (
            "appraisals",
            "kpi-setup",
            "performance-lifecycle",
            "attendance-patterns",
            "documents",
            "contracts",
            "pro",
            "insurance",
        ):
            response = get_hr_analytics(
                session,
                principal,
                category,
                date(2026, 12, 1),
                date(2026, 12, 30),
                0,
                50,
                None,
                None,
                "date",
                "desc",
            )
            assert response.available is True
            assert response.total == 0
