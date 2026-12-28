from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints

Name = Annotated[str, StringConstraints(min_length=1, max_length=200, strip_whitespace=True)]
Phone = Annotated[str, StringConstraints(max_length=50, strip_whitespace=True)]
ArabicName = Annotated[str, StringConstraints(max_length=200, strip_whitespace=True)]
Currency = Literal["AED", "SAR", "USD"]
VatCode = Literal["EX", "OS", "RC", "SR", "ZR"]
PoStatus = Literal[
    "draft",
    "waiting_for_approval",
    "approved",
    "sent",
    "partly_received",
    "received",
    "closed",
    "cancelled",
]


class SupplierCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name
    name_ar: ArabicName | None = None
    phone: Phone | None = None
    email: EmailStr | None = None
    vat_trn: str | None = Field(default=None, min_length=15, max_length=15)
    currency: Currency = "AED"
    payment_terms_days: int = Field(default=30, ge=0)
    delivery_time_days: int | None = Field(default=None, ge=0)
    address: str | None = Field(default=None, max_length=2000)
    address_ar: ArabicName | None = None
    note: str | None = Field(default=None, max_length=4000)
    active: bool = True


class SupplierUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name | None = None
    name_ar: ArabicName | None = None
    phone: Phone | None = None
    email: EmailStr | None = None
    vat_trn: str | None = Field(default=None, min_length=15, max_length=15)
    currency: Currency | None = None
    payment_terms_days: int | None = Field(default=None, ge=0)
    delivery_time_days: int | None = Field(default=None, ge=0)
    address: str | None = Field(default=None, max_length=2000)
    address_ar: ArabicName | None = None
    note: str | None = Field(default=None, max_length=4000)
    active: bool | None = None


class SupplierResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    code: str
    name: str
    name_ar: str | None
    phone: str | None
    email: str | None
    vat_trn: str | None
    currency: str
    payment_terms_days: int
    delivery_time_days: int | None
    address: str | None
    address_ar: str | None
    note: str | None
    active: bool


class SupplierListResponse(BaseModel):
    items: list[SupplierResponse]
    total: int


class PurchaseOrderItemCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: UUID
    quantity: Decimal = Field(gt=0, decimal_places=4)
    unit_price: Decimal = Field(ge=0, decimal_places=2)
    discount_percent: Decimal = Field(default=Decimal("0"), ge=0, le=100, decimal_places=2)


class PurchaseOrderCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    supplier_id: UUID
    location_id: UUID
    order_date: date
    expected_date: date | None = None
    supplier_reference: str | None = Field(default=None, max_length=200)
    prices_include_tax: bool = True
    note: str | None = Field(default=None, max_length=4000)
    items: list[PurchaseOrderItemCreate] = Field(min_length=1)


class PurchaseOrderItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    product_id: UUID
    unit_id: UUID
    product_name: str
    sku: str | None
    unit_code: str
    quantity: Decimal
    unit_price: Decimal
    discount_percent: Decimal
    vat_code: VatCode | None
    tax_amount: Decimal
    line_total: Decimal


class PurchaseOrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    number: str
    supplier_id: UUID
    location_id: UUID
    order_date: date
    expected_date: date | None
    supplier_reference: str | None
    prices_include_tax: bool
    status: PoStatus
    note: str | None
    subtotal: Decimal
    discount_total: Decimal
    tax_total: Decimal
    grand_total: Decimal
    items: list[PurchaseOrderItemResponse] = []


class PurchaseOrderListResponse(BaseModel):
    items: list[PurchaseOrderResponse]
    total: int


class PurchaseOrderUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    supplier_id: UUID | None = None
    location_id: UUID | None = None
    order_date: date | None = None
    expected_date: date | None = None
    supplier_reference: str | None = None
    prices_include_tax: bool | None = None
    note: str | None = None
    items: list[PurchaseOrderItemCreate] | None = Field(default=None, min_length=1)


class PurchaseOrderStatusAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: PoStatus
