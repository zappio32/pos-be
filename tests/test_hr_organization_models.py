from uuid import uuid4

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from pos_api.db.base import Base
from pos_api.db.models import HRDepartment, HRDesignation, Tenant


@pytest.fixture
def session():
    engine = create_engine("sqlite://")
    event.listen(
        engine,
        "connect",
        lambda connection, _: connection.execute("PRAGMA foreign_keys=ON"),
    )
    Base.metadata.create_all(engine)
    with Session(engine) as db_session:
        yield db_session
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_hr_organization_masters_are_tenant_scoped(session: Session) -> None:
    tenant = Tenant(name="Company A")
    other_tenant = Tenant(name="Company B")
    session.add_all([tenant, other_tenant])
    session.flush()

    department = HRDepartment(tenant_id=tenant.id, name="Operations")
    designation = HRDesignation(tenant_id=tenant.id, name="Manager")
    other_department = HRDepartment(tenant_id=other_tenant.id, name="Operations")
    session.add_all([department, designation, other_department])
    session.commit()

    assert department.tenant_id == tenant.id
    assert designation.tenant_id == tenant.id
    assert other_department.tenant_id == other_tenant.id


def test_hr_organization_masters_reject_unknown_tenant(session: Session) -> None:
    session.add(HRDepartment(tenant_id=uuid4(), name="Operations"))
    with pytest.raises(IntegrityError):
        session.commit()


def test_duplicate_names_are_not_blocked_without_reference_evidence(session: Session) -> None:
    tenant = Tenant(name="Company A")
    session.add(tenant)
    session.flush()
    session.add_all(
        [
            HRDepartment(tenant_id=tenant.id, name="Operations"),
            HRDepartment(tenant_id=tenant.id, name="Operations"),
        ]
    )
    session.commit()
    assert session.query(HRDepartment).count() == 2
