from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints

from pos_api.schemas.auth import UserIdentifier

DisplayName = Annotated[str, StringConstraints(min_length=1, max_length=200, strip_whitespace=True)]


class LocationSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    code: str | None
    location_type: str
    active: bool


class UserCreate(BaseModel):
    name: DisplayName
    user_identifier: UserIdentifier
    email: EmailStr
    role_code: Annotated[str, StringConstraints(min_length=1, max_length=40)]
    location_ids: list[UUID] = Field(default_factory=list)


class UserUpdate(BaseModel):
    name: DisplayName | None = None
    email: EmailStr | None = None
    user_identifier: UserIdentifier | None = None
    role_code: Annotated[str, StringConstraints(min_length=1, max_length=40)] | None = None
    membership_status: Literal["active", "disabled"] | None = None
    location_ids: list[UUID] | None = None


class UserSummary(BaseModel):
    id: UUID
    name: str
    email: str | None
    user_identifier: str | None
    role_code: str | None
    role_name: str | None
    account_status: str
    membership_status: str
    locations: list[LocationSummary]


class UserListResponse(BaseModel):
    items: list[UserSummary]
    offset: int
    limit: int
    total: int


class RoleSummary(BaseModel):
    code: str
    name: str
    permissions: list[str]


class AuditEventSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    actor_user_id: UUID | None
    target_user_id: UUID | None
    tenant_id: UUID | None
    location_id: UUID | None
    action: str
    result: str
    request_id: str
    source_ip: str | None
    created_at: datetime


class AuditEventListResponse(BaseModel):
    items: list[AuditEventSummary]
    offset: int
    limit: int
    total: int
