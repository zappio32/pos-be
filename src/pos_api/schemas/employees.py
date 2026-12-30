from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, StringConstraints, field_validator

EmployeeName = Annotated[
    str, StringConstraints(min_length=1, max_length=200, strip_whitespace=True)
]
OptionalText = Annotated[str, StringConstraints(strip_whitespace=True)]
RoutingCode = Annotated[str, StringConstraints(pattern=r"^\d{9}$")]
EmployeeStatus = Literal["Joining", "Active", "Left"]
EmployeeReason = Annotated[str, StringConstraints(min_length=1, strip_whitespace=True)]


class EmployeeCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: EmployeeName
    login_user_id: UUID | None = None
    employer_registration: OptionalText | None = None
    visa_sponsor: OptionalText | None = None
    work_location_id: UUID | None = None
    designation_id: UUID | None = None
    department_id: UUID | None = None
    reports_to_id: UUID | None = None
    joining_date: date | None = None
    mobile: Annotated[str, StringConstraints(max_length=50, strip_whitespace=True)] | None = None
    work_email: EmailStr | None = None
    nationality: OptionalText | None = None
    arabic_name: OptionalText | None = None
    known_as: OptionalText | None = None
    gender: OptionalText | None = None
    date_of_birth: date | None = None
    marital_status: OptionalText | None = None
    work_schedule: OptionalText | None = None
    grade: OptionalText | None = None
    person_id_in_wps: OptionalText | None = None
    personal_email: EmailStr | None = None
    home_address: OptionalText | None = None
    emergency_contact_name: OptionalText | None = None
    emergency_contact_phone: Annotated[
        str, StringConstraints(max_length=50, strip_whitespace=True)
    ] | None = None
    emergency_relationship: OptionalText | None = None
    paid_by: OptionalText | None = None
    bank_or_exchange_house: OptionalText | None = None
    iban: OptionalText | None = None
    card_or_account_number: OptionalText | None = None
    commission_on_own_sales: Decimal | None = None
    bank_routing_code: RoutingCode | None = None


class EmployeeUpdate(EmployeeCreate):
    full_name: EmployeeName | None = None

    @field_validator("full_name", mode="before")
    @classmethod
    def full_name_cannot_be_null(cls, value: str | None) -> str | None:
        if value is None:
            raise ValueError("Full name cannot be null")
        return value


class EmployeeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    full_name: str
    status: EmployeeStatus | None
    created_at: datetime
    updated_at: datetime


class EmployeeListItem(BaseModel):
    id: UUID
    full_name: str
    designation_name: str | None
    department_name: str | None
    work_location_name: str | None
    status: EmployeeStatus | None
    joining_date: date | None


class EmployeeDetailResponse(BaseModel):
    id: UUID
    full_name: str
    reports_to_name: str | None
    designation_name: str | None
    department_name: str | None
    work_location_name: str | None
    status: EmployeeStatus | None
    joining_date: date | None
    leaving_date: date | None
    leaving_reason: str | None = None
    mobile: str | None
    work_email: str | None
    employer_registration: str | None
    visa_sponsor: str | None
    nationality: str | None
    grade: str | None
    login_user_id: UUID | None = None
    work_location_id: UUID | None = None
    designation_id: UUID | None = None
    department_id: UUID | None = None
    reports_to_id: UUID | None = None
    arabic_name: str | None = None
    known_as: str | None = None
    gender: str | None = None
    date_of_birth: date | None = None
    marital_status: str | None = None
    work_schedule: str | None = None
    person_id_in_wps: str | None = None
    personal_email: str | None = None
    home_address: str | None = None
    emergency_contact_name: str | None = None
    emergency_contact_phone: str | None = None
    emergency_relationship: str | None = None
    paid_by: str | None = None
    bank_or_exchange_house: str | None = None
    iban: str | None = None
    card_or_account_number: str | None = None
    commission_on_own_sales: Decimal | None = None
    bank_routing_code: str | None = None


class EmployeeListResponse(BaseModel):
    items: list[EmployeeListItem]
    offset: int
    limit: int
    total: int


class EmployeeJoinInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    first_working_day: date


class EmployeeLeavingInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    last_working_day: date
    reason: EmployeeReason


class EmployeeHistoryEvent(BaseModel):
    id: UUID
    event_type: str
    actor_name: str | None
    created_at: datetime
    details: dict[str, object] | None


class EmployeeHistoryResponse(BaseModel):
    items: list[EmployeeHistoryEvent]


class EmployeeReference(BaseModel):
    id: UUID
    name: str


class EmployeeLoginReference(BaseModel):
    id: UUID
    name: str
    user_identifier: str | None


class EmployeeOptions(BaseModel):
    locations: list[EmployeeReference]
    departments: list[EmployeeReference]
    designations: list[EmployeeReference]
    reports_to: list[EmployeeReference]
    logins: list[EmployeeLoginReference]
