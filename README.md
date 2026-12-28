# POS Operations API

FastAPI foundation for the POS business management application. The current API exposes liveness and database-readiness checks only; business workflows are not enabled until their reference rules are verified.

## Development

1. Create and activate a Python 3.12+ environment.
2. Install with `pip install -e ".[dev]"`.
3. Copy `.env.example` to `.env`, set a private `POSTGRES_PASSWORD`, and set matching local `DATABASE_URL` and `TEST_DATABASE_URL` values. Keep `.env` untracked.
4. Start PostgreSQL with `docker compose up -d` and wait for `docker compose ps` to show it healthy.
5. Create the separate integration-test database with `docker compose exec -T postgres sh -c 'createdb -U "$POSTGRES_USER" "${POSTGRES_DB}_test"'`.
6. Apply migrations to the development database with `alembic upgrade head`.
7. Run `uvicorn pos_api.main:app --reload --app-dir src`.
8. Run `pytest` and `ruff check .`.

The Compose service binds PostgreSQL only to `127.0.0.1` on configurable `POSTGRES_HOST_PORT` (default `5434`), joins a private user-defined Docker bridge network, and stores its data in the named `POSTGRES_VOLUME_NAME` volume. `docker compose restart postgres` preserves that volume. Do not remove the volume to reset the database.

`GET /api/v1/health` reports process liveness. `GET /api/v1/ready` verifies database connectivity and returns HTTP 503 when no database is configured or available.

## Current identity/scope schema

Alembic revision `f1b6a2907c4d` adds tenant records, global user identities, tenant memberships, the 13 observed fixed role names, and tenant-owned locations with the approved `branch`, `store`, `office`, and `warehouse` types. It does not implement passwords, sessions, permission grants, audit events, or user-management APIs. The role names are catalog data only; they do not carry effective access rights.

Apply migrations only to the intended development database after setting `DATABASE_URL` through local secret/environment configuration. Do not point it at MISBA or another production database.

The PostgreSQL migration integration test uses `TEST_DATABASE_URL` from the process environment or the ignored local `.env`, and requires a database name ending in `_test`. It creates a unique temporary schema, applies the migration, checks the schema/catalog, tests downgrade, and drops only that temporary schema. The test is skipped when the variable is absent; never configure it with production credentials or a production database.
