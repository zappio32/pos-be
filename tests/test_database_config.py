import pytest
from fastapi import FastAPI, Request
from pydantic import ValidationError
from sqlalchemy import create_engine, func, select

from pos_api.config import Settings
from pos_api.db.base import Base
from pos_api.db.engine import create_database_engine
from pos_api.db.models import Tenant
from pos_api.db.session import create_session_factory, get_db_session


def test_empty_database_url_is_treated_as_unconfigured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", "")

    assert Settings(_env_file=None).database_url is None


def test_security_timeouts_and_limits_must_be_positive() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, session_idle_minutes=0)


def test_engine_connects_and_can_be_disposed() -> None:
    engine = create_database_engine("sqlite://")
    try:
        with engine.connect() as connection:
            assert connection.scalar(select(1)) == 1
    finally:
        engine.dispose()


def test_session_dependency_rolls_back_uncommitted_work_on_cleanup() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    app = FastAPI()
    session_factory = create_session_factory(engine)
    app.state.session_factory = session_factory
    request = Request(
        {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": "/",
            "raw_path": b"/",
            "query_string": b"",
            "headers": [],
            "client": ("test", 0),
            "server": ("test", 80),
            "app": app,
        }
    )
    dependency = get_db_session(request)
    session = next(dependency)

    try:
        session.add(Tenant(name="Uncommitted"))
        session.flush()
    finally:
        dependency.close()

    with session_factory() as verification_session:
        tenant_count = verification_session.scalar(select(func.count()).select_from(Tenant))
    engine.dispose()

    assert tenant_count == 0
