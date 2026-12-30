from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

HRAnalyticsCategory = Literal[
    "headcount",
    "movement",
    "attrition",
    "recruitment",
    "appraisals",
    "kpi-setup",
    "performance-lifecycle",
    "attendance-patterns",
    "documents",
    "contracts",
    "pro",
    "insurance",
    "nationality",
]


class HRAnalyticsKpi(BaseModel):
    label: str
    value: int | float | str | None
    formula_status: Literal["verified", "pending"]


class HRAnalyticsBreakdown(BaseModel):
    label: str
    value: int


class HRAnalyticsRow(BaseModel):
    id: str
    employee_id: UUID | None = None
    employee_number: str | None = None
    full_name: str
    event_date: date | None = None
    event_type: str | None = None
    reason: str | None = None
    department: str | None = None
    nationality: str | None = None
    status: str | None = None
    details: dict[str, object] | None = None


HRAnalyticsSort = Literal[
    "date",
    "type",
    "number",
    "full_name",
    "department",
    "reason",
    "nationality",
    "employees",
]


class HRAnalyticsResponse(BaseModel):
    category: HRAnalyticsCategory
    from_date: date
    to_date: date
    available: bool
    formula_status: Literal["verified", "partial", "pending"]
    kpis: list[HRAnalyticsKpi] = []
    breakdowns: list[HRAnalyticsBreakdown] = []
    rows: list[HRAnalyticsRow] = []
    offset: int = 0
    limit: int = 50
    total: int = 0
    message: str | None = None
