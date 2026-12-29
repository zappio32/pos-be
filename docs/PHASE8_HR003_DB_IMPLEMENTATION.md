# P8-HR-003 — Backend database foundation

Checkpoint: 2026-12-29

## Implemented

- Added `hr_department` and `hr_designation` SQLAlchemy models.
- Both records have UUID primary keys, a required `tenant_id`, required `name`, and created/updated timestamps.
- Tenant foreign keys cascade when a tenant is removed; tenant indexes support tenant-scoped queries.
- Added Alembic revision `c3a7f19d2e61`, after `847ff43fc393`.
- Exported both models from `pos_api.db.models` so Alembic metadata includes them.
- Added model tests for tenant ownership, invalid tenant references, and intentionally unassumed duplicate-name behavior.

## Deliberately not modeled

The available MISBA evidence does not establish the database contracts for these items:

- Employer registration fields and lifecycle.
- Grade fields and lifecycle.
- Department `Part of` relationship/cardinality.
- Department `Head` relationship to an employee record.
- Duplicate-name rules, active/inactive state, delete behavior, and edit rules.
- HR organization permissions and record/location scope.

Those fields and relationships are therefore not represented as guessed columns or foreign keys. The pasted frontend's local form fields are a UI-only shell and are not sufficient evidence of the backend contract.

## Not included in this database-only slice

No HR API routes, create/update/delete workflows, permission grants, or frontend API integration were added. Those depend on the unverified behavior listed above. In particular, this migration alone does not make the existing UI Save button persistent.

## Verification

- `tests/test_hr_organization_models.py` and `tests/test_identity_models.py`: 12 passed.
- Full backend suite was attempted but did not complete in this execution environment.
- Ruff is not installed in this execution environment.
- Apply the migration only against the approved disposable test database first, then verify the migration against the project's configured PostgreSQL environment before deployment.
