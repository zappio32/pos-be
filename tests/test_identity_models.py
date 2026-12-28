from collections.abc import Iterator
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from pos_api.db.base import Base
from pos_api.db.models import (
    BusinessLocation,
    SystemRole,
    Tenant,
    TenantMembership,
    UserAccount,
)


@pytest.fixture
def session() -> Iterator[Session]:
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


def test_membership_and_location_are_scoped_to_tenant(session: Session) -> None:
    tenant = Tenant(name="Example Company")
    user = UserAccount(name="Example User")
    session.add_all([tenant, user, SystemRole(code="store_manager", name="Store Manager")])
    session.flush()
    membership = TenantMembership(
        tenant_id=tenant.id,
        user_id=user.id,
        user_identifier="example.user",
        role_code="store_manager",
    )
    location = BusinessLocation(
        tenant_id=tenant.id,
        name="Main Store",
        code="MAIN",
        location_type="store",
        active=True,
    )
    session.add_all([membership, location])
    session.commit()

    persisted_membership = session.get(TenantMembership, (tenant.id, user.id))
    assert persisted_membership is not None
    assert persisted_membership.role_code == "store_manager"
    assert location.tenant_id == tenant.id


def test_user_can_have_memberships_in_two_tenants(session: Session) -> None:
    tenant = Tenant(name="Tenant A")
    other_tenant = Tenant(name="Tenant B")
    user = UserAccount(name="User")
    session.add_all(
        [
            tenant,
            other_tenant,
            user,
            SystemRole(code="cashier", name="Cashier"),
            SystemRole(code="accountant", name="Accountant"),
        ]
    )
    session.flush()
    session.add_all(
        [
            TenantMembership(
                tenant_id=tenant.id,
                user_id=user.id,
                role_code="cashier",
            ),
            TenantMembership(
                tenant_id=other_tenant.id,
                user_id=user.id,
                role_code="accountant",
            ),
        ]
    )
    session.commit()

    tenant_a_membership = session.get(TenantMembership, (tenant.id, user.id))
    tenant_b_membership = session.get(TenantMembership, (other_tenant.id, user.id))
    assert tenant_a_membership is not None
    assert tenant_b_membership is not None
    assert tenant_a_membership.role_code == "cashier"
    assert tenant_b_membership.role_code == "accountant"


def test_location_rejects_unapproved_location_type(session: Session) -> None:
    tenant = Tenant(name="Example Company")
    session.add(tenant)
    session.flush()
    session.add(
        BusinessLocation(
            id=uuid4(),
            tenant_id=tenant.id,
            name="Invalid Location",
            location_type="virtual",
            active=True,
        )
    )

    with pytest.raises(IntegrityError):
        session.commit()


def test_duplicate_tenant_membership_is_rejected(session: Session) -> None:
    tenant = Tenant(name="Example Company")
    user = UserAccount(name="Example User")
    session.add_all([tenant, user])
    session.flush()
    session.add_all(
        [
            TenantMembership(tenant_id=tenant.id, user_id=user.id),
            TenantMembership(tenant_id=tenant.id, user_id=user.id),
        ]
    )

    with pytest.raises(IntegrityError):
        session.commit()


def test_membership_rejects_missing_tenant(session: Session) -> None:
    user = UserAccount(name="Example User")
    session.add(user)
    session.flush()
    session.add(TenantMembership(tenant_id=uuid4(), user_id=user.id))

    with pytest.raises(IntegrityError):
        session.commit()


def test_role_name_must_be_unique(session: Session) -> None:
    session.add_all(
        [
            SystemRole(code="role_a", name="Repeated"),
            SystemRole(code="role_b", name="Repeated"),
        ]
    )

    with pytest.raises(IntegrityError):
        session.commit()


def test_tenant_user_identifier_is_case_insensitively_unique(session: Session) -> None:
    tenant = Tenant(name="Example Company", code="example")
    first = UserAccount(name="First")
    second = UserAccount(name="Second")
    session.add_all(
        [
            tenant,
            first,
            second,
            SystemRole(code="cashier", name="Cashier"),
        ]
    )
    session.flush()
    session.add_all(
        [
            TenantMembership(
                tenant_id=tenant.id,
                user_id=first.id,
                user_identifier="cashier.one",
                role_code="cashier",
            ),
            TenantMembership(
                tenant_id=tenant.id,
                user_id=second.id,
                user_identifier="Cashier.One",
                role_code="cashier",
            ),
        ]
    )

    with pytest.raises(IntegrityError):
        session.commit()


def test_location_code_is_case_insensitively_unique_per_tenant(session: Session) -> None:
    tenant = Tenant(name="Example Company")
    other_tenant = Tenant(name="Other Company")
    session.add_all([tenant, other_tenant])
    session.flush()
    session.add_all(
        [
            BusinessLocation(
                tenant_id=tenant.id,
                name="Main Store",
                code="MAIN",
                location_type="store",
                active=True,
            ),
            BusinessLocation(
                tenant_id=other_tenant.id,
                name="Other Main Store",
                code="main",
                location_type="store",
                active=True,
            ),
        ]
    )
    session.commit()

    session.add(
        BusinessLocation(
            tenant_id=tenant.id,
            name="Duplicate Main Store",
            code="main",
            location_type="branch",
            active=True,
        )
    )
    with pytest.raises(IntegrityError):
        session.commit()


def test_membership_rejects_non_catalog_role(session: Session) -> None:
    tenant = Tenant(name="Example Company")
    user = UserAccount(name="User")
    session.add_all([tenant, user, SystemRole(code="custom", name="Custom")])
    session.flush()
    session.add(
        TenantMembership(
            tenant_id=tenant.id,
            user_id=user.id,
            user_identifier="custom.user",
            role_code="custom",
        )
    )

    with pytest.raises(IntegrityError):
        session.commit()
