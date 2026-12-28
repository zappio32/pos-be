from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, StringConstraints, model_validator

from pos_api.schemas.company import Emirate
from pos_api.schemas.identity import LocationSummary

LocationName = Annotated[
    str, StringConstraints(min_length=1, max_length=200, strip_whitespace=True)
]
LocationCode = Annotated[str, StringConstraints(min_length=1, max_length=40, strip_whitespace=True)]
LocationArabicName = Annotated[str, StringConstraints(max_length=200, strip_whitespace=True)]
LocationPhone = Annotated[str, StringConstraints(max_length=50, strip_whitespace=True)]
LocationAddress = Annotated[str, StringConstraints(max_length=2000, strip_whitespace=True)]
LocationType = Literal["branch", "store", "office", "warehouse"]


class LocationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: LocationName
    code: LocationCode | None = None
    name_ar: LocationArabicName | None = None
    contact_email: EmailStr | None = None
    contact_phone: LocationPhone | None = None
    address: LocationAddress | None = None
    address_ar: LocationAddress | None = None
    emirate: Emirate | None = None
    location_type: LocationType
    active: bool = True


class LocationDetails(LocationSummary):
    model_config = ConfigDict(from_attributes=True)

    name_ar: str | None
    contact_email: EmailStr | None
    contact_phone: str | None
    address: str | None
    address_ar: str | None
    emirate: Emirate | None


class LocationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: LocationName | None = None
    code: LocationCode | None = None
    name_ar: LocationArabicName | None = None
    contact_email: EmailStr | None = None
    contact_phone: LocationPhone | None = None
    address: LocationAddress | None = None
    address_ar: LocationAddress | None = None
    emirate: Emirate | None = None
    location_type: LocationType | None = None
    active: bool | None = None

    @model_validator(mode="after")
    def validate_patch(self) -> "LocationUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one location field must be provided")
        for field in ("name", "location_type", "active"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field.replace('_', ' ').capitalize()} cannot be null")
        return self
