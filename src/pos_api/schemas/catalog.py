from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Name = Annotated[str, StringConstraints(min_length=1, max_length=200, strip_whitespace=True)]
Code = Annotated[str, StringConstraints(min_length=1, max_length=20, strip_whitespace=True)]
Sku = Annotated[str, StringConstraints(max_length=80, strip_whitespace=True)]
Barcode = Annotated[str, StringConstraints(max_length=80, strip_whitespace=True)]
ArabicName = Annotated[str, StringConstraints(max_length=200, strip_whitespace=True)]
VatCode = Literal["EX", "OS", "RC", "SR", "ZR"]
ProductType = Literal["stocked", "service"]
TrackType = Literal["quantity", "batch"]


class CategoryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name
    name_ar: ArabicName | None = None
    active: bool = True


class CategoryUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name | None = None
    name_ar: ArabicName | None = None
    active: bool | None = None

    @model_validator(mode="after")
    def require_changes(self) -> "CategoryUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided")
        return self


class CategoryResponse(CategoryCreate):
    model_config = ConfigDict(from_attributes=True)

    id: UUID


class BrandCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name
    name_ar: ArabicName | None = None
    active: bool = True


class BrandUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name | None = None
    name_ar: ArabicName | None = None
    active: bool | None = None

    @model_validator(mode="after")
    def require_changes(self) -> "BrandUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided")
        return self


class BrandResponse(BrandCreate):
    model_config = ConfigDict(from_attributes=True)

    id: UUID


class UnitCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name
    code: Code
    name_ar: ArabicName | None = None
    decimals: int = Field(default=0, ge=0, le=3)
    active: bool = True


class UnitUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name | None = None
    code: Code | None = None
    name_ar: ArabicName | None = None
    decimals: int | None = Field(default=None, ge=0, le=3)
    active: bool | None = None

    @model_validator(mode="after")
    def require_changes(self) -> "UnitUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided")
        return self


class UnitResponse(UnitCreate):
    model_config = ConfigDict(from_attributes=True)

    id: UUID


class ProductCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name
    name_ar: ArabicName | None = None
    description: str | None = Field(default=None, max_length=4000)
    sku: Sku | None = None
    barcode: Barcode | None = None
    category_id: UUID | None = None
    brand_id: UUID | None = None
    unit_id: UUID
    selling_price: Decimal = Field(default=Decimal("0"), ge=0, decimal_places=2)
    vat_code: VatCode | None = None
    product_type: ProductType = "stocked"
    track_type: TrackType = "quantity"
    track_expiry: bool = False
    active: bool = True


class ProductUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name | None = None
    name_ar: ArabicName | None = None
    description: str | None = Field(default=None, max_length=4000)
    sku: Sku | None = None
    barcode: Barcode | None = None
    category_id: UUID | None = None
    brand_id: UUID | None = None
    unit_id: UUID | None = None
    selling_price: Decimal | None = Field(default=None, ge=0, decimal_places=2)
    vat_code: VatCode | None = None
    product_type: ProductType | None = None
    track_type: TrackType | None = None
    track_expiry: bool | None = None
    active: bool | None = None

    @model_validator(mode="after")
    def require_changes(self) -> "ProductUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided")
        return self


class ProductResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    name_ar: str | None
    description: str | None
    sku: str | None
    barcode: str | None
    category_id: UUID | None
    brand_id: UUID | None
    unit_id: UUID
    selling_price: Decimal
    vat_code: str | None
    product_type: str
    track_type: str
    track_expiry: bool
    active: bool


class ProductListResponse(BaseModel):
    items: list[ProductResponse]
    total: int
