from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from pos_api.db.session import get_db_session
from pos_api.dependencies import Principal, employees_read_required
from pos_api.schemas.hr_analytics import HRAnalyticsCategory, HRAnalyticsResponse
from pos_api.services.hr_analytics import get_hr_analytics

router = APIRouter(prefix="/api/v1/hr-analytics", tags=["hr-analytics"])


@router.get("/{category}", response_model=HRAnalyticsResponse)
def get_category_analytics(
    category: HRAnalyticsCategory,
    principal: Principal = Depends(employees_read_required),
    session: Session = Depends(get_db_session),
    from_date: Annotated[date | None, Query()] = None,
    to_date: Annotated[date | None, Query()] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    source: Annotated[str | None, Query(max_length=100)] = None,
    designation_id: UUID | None = None,
    sort: Annotated[str, Query(max_length=30)] = "date",
    order: Annotated[str, Query(pattern="^(asc|desc)$")] = "desc",
) -> HRAnalyticsResponse:
    today = date.today()
    effective_from = from_date or today
    effective_to = to_date or today
    return get_hr_analytics(
        session,
        principal,
        category,
        effective_from,
        effective_to,
        offset,
        limit,
        source,
        designation_id,
        sort,
        order,
    )
