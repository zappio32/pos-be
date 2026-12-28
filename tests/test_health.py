import pytest
from httpx import ASGITransport, AsyncClient

from pos_api.config import Settings
from pos_api.main import create_app


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.mark.anyio
async def test_health_reports_process_liveness() -> None:
    application = create_app(Settings(database_url=None))
    async with AsyncClient(
        transport=ASGITransport(app=application),
        base_url="http://test",
    ) as client:
        response = await client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.anyio
async def test_readiness_is_unavailable_without_database_configuration() -> None:
    application = create_app(Settings(database_url=None))
    async with AsyncClient(
        transport=ASGITransport(app=application),
        base_url="http://test",
    ) as client:
        response = await client.get("/api/v1/ready")

    assert response.status_code == 503
    assert response.json() == {"detail": "Database is not configured"}


@pytest.mark.anyio
async def test_readiness_is_unavailable_when_database_connection_fails() -> None:
    application = create_app(Settings(database_url="postgresql+psycopg://127.0.0.1:1/pos_app"))
    try:
        async with AsyncClient(
            transport=ASGITransport(app=application),
            base_url="http://test",
        ) as client:
            response = await client.get("/api/v1/ready")
    finally:
        application.state.database_engine.dispose()

    assert response.status_code == 503
    assert response.json() == {"detail": "Database unavailable"}
