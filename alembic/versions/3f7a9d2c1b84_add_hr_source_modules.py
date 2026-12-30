"""Add normalized HR source modules.

Revision ID: 3f7a9d2c1b84
Revises: d4b8c2e9f610
Create Date: 2026-12-30
"""

from collections.abc import Sequence

import pos_api.db.models  # noqa: F401
from alembic import op
from pos_api.db.base import Base

revision: str = "3f7a9d2c1b84"
down_revision: str | Sequence[str] | None = "d4b8c2e9f610"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = (
    "hr_recruitment_source",
    "hr_requisition",
    "hr_candidate",
    "hr_application",
    "hr_offer",
    "hr_appraisal_cycle",
    "hr_appraisal",
    "hr_kpi",
    "hr_objective",
    "hr_kpi_update",
    "hr_improvement_plan",
    "hr_attendance",
    "hr_employee_document",
    "hr_employee_contract",
    "hr_pro_checklist_template",
    "hr_pro_process",
    "hr_pro_process_step",
    "hr_insurance_provider",
    "hr_insurance_policy",
    "hr_employee_insurance",
)


def upgrade() -> None:
    tables = [Base.metadata.tables[name] for name in TABLES]
    Base.metadata.create_all(bind=op.get_bind(), tables=tables)


def downgrade() -> None:
    bind = op.get_bind()
    for name in reversed(TABLES):
        Base.metadata.tables[name].drop(bind=bind, checkfirst=True)
