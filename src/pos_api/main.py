from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from pos_api.config import Settings, get_settings
from pos_api.db.engine import create_database_engine
from pos_api.db.session import create_session_factory
from pos_api.logging_config import configure_logging
from pos_api.routers.accounting import router as accounting_router
from pos_api.routers.audit import router as audit_router
from pos_api.routers.auth import router as auth_router
from pos_api.routers.catalog import router as catalog_router
from pos_api.routers.company import router as company_router
from pos_api.routers.employees import router as employees_router
from pos_api.routers.health import router as health_router
from pos_api.routers.hr_analytics import router as hr_analytics_router
from pos_api.routers.hr_modules import router as hr_modules_router
from pos_api.routers.locations import router as locations_router
from pos_api.routers.purchasing import router as purchasing_router
from pos_api.routers.roles import router as roles_router
from pos_api.routers.sales import router as sales_router
from pos_api.routers.users import router as users_router
from pos_api.services.audit import purge_expired_audit_events


def create_app(settings: Settings | None = None) -> FastAPI:
    configure_logging()
    app_settings = settings or get_settings()

    database_engine: Engine | None = (
        create_database_engine(app_settings.database_url) if app_settings.database_url else None
    )
    session_factory: sessionmaker[Session] | None = (
        create_session_factory(database_engine) if database_engine is not None else None
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None, None]:
        try:
            if session_factory is not None:
                with session_factory() as session:
                    purge_expired_audit_events(session)
                    session.commit()
            yield
        finally:
            if database_engine is not None:
                database_engine.dispose()

    application = FastAPI(
        title=app_settings.app_name,
        version="0.1.0",
        lifespan=lifespan,
    )
    application.state.settings = app_settings
    application.state.database_engine = database_engine
    application.state.session_factory = session_factory
    application.add_middleware(
        CORSMiddleware,
        allow_origins=app_settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH"],
        allow_headers=["Accept", "Content-Type", "X-CSRF-Token"],
        expose_headers=["X-Request-ID"],
    )

    @application.middleware("http")
    async def add_request_id(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        request.state.request_id = uuid4().hex
        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        return response

    application.include_router(health_router)
    application.include_router(auth_router)
    application.include_router(company_router)
    application.include_router(locations_router)
    application.include_router(catalog_router)
    application.include_router(purchasing_router)
    application.include_router(sales_router)
    application.include_router(users_router)
    application.include_router(roles_router)
    application.include_router(audit_router)
    application.include_router(accounting_router)
    application.include_router(employees_router)
    application.include_router(hr_analytics_router)
    application.include_router(hr_modules_router)
    return application


app = create_app()
