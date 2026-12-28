from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, StringConstraints, model_validator

CompanyName = Annotated[str, StringConstraints(min_length=1, max_length=200, strip_whitespace=True)]
ArabicName = Annotated[str, StringConstraints(max_length=200, strip_whitespace=True)]
Phone = Annotated[str, StringConstraints(max_length=50, strip_whitespace=True)]
RegisteredAddress = Annotated[str, StringConstraints(max_length=2000, strip_whitespace=True)]
VatTrn = Annotated[str, StringConstraints(pattern=r"^\d{15}$")]
Emirate = Literal[
    "Abu Dhabi",
    "Dubai",
    "Sharjah",
    "Ajman",
    "Umm Al Quwain",
    "Ras Al Khaimah",
    "Fujairah",
]
Jurisdiction = Literal["Mainland", "Free zone", "Designated zone"]
BusinessType = Literal[
    "Retail",
    "General retail",
    "Grocery and supermarket",
    "Fashion and apparel",
    "Electronics and mobiles",
    "Department store",
    "Furniture",
    "Modular furniture",
    "Modular kitchens",
    "Tiles and flooring",
    "Sanitary ware and bathrooms",
    "Building materials",
]


class CompanyProfile(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    code: str | None
    name_ar: str | None
    contact_email: EmailStr | None
    contact_phone: str | None
    registered_address: str | None
    vat_trn: VatTrn | None
    vat_registered: bool
    emirate: Emirate | None
    jurisdiction: Jurisdiction | None
    business_type: BusinessType | None


class CompanyProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: CompanyName | None = None
    name_ar: ArabicName | None = None
    contact_email: EmailStr | None = None
    contact_phone: Phone | None = None
    registered_address: RegisteredAddress | None = None
    vat_trn: VatTrn | None = None
    vat_registered: bool | None = None
    emirate: Emirate | None = None
    jurisdiction: Jurisdiction | None = None
    business_type: BusinessType | None = None

    @model_validator(mode="after")
    def validate_patch(self) -> "CompanyProfileUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one company field must be provided")
        if "name" in self.model_fields_set and self.name is None:
            raise ValueError("Company name cannot be null")
        if "vat_registered" in self.model_fields_set and self.vat_registered is None:
            raise ValueError("VAT registration status cannot be null")
        return self
