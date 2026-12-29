from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints, model_validator

Name = Annotated[str, StringConstraints(min_length=1, max_length=200, strip_whitespace=True)]
Phone = Annotated[str, StringConstraints(max_length=50, strip_whitespace=True)]
ArabicName = Annotated[str, StringConstraints(max_length=200, strip_whitespace=True)]
Currency = Literal["AED", "SAR", "USD"]
VatCode = Literal["EX", "OS", "RC", "SR", "ZR"]
QuotationStatus = Literal[
    "draft",
    "sent",
    "accepted",
    "declined",
    "turned_into_order",
    "cancelled",
]
SalesOrderStatus = Literal[
    "draft",
    "waiting_for_approval",
    "confirmed",
    "partly_delivered",
    "delivered",
    "closed",
    "cancelled",
]


class CustomerCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str | None = Field(default=None, max_length=40)
    name: Name
    name_ar: ArabicName | None = None
    customer_type: Literal["business", "individual"] = "business"
    contact_person: str | None = Field(default=None, max_length=200)
    contact_role: str | None = Field(default=None, max_length=200)
    phone: Phone | None = None
    alternate_phone: Phone | None = None
    email: EmailStr | None = None
    vat_trn: str | None = Field(default=None, min_length=15, max_length=15)
    currency: Currency = "AED"
    payment_terms_days: int = Field(default=0, ge=0)
    credit_limit: Decimal | None = Field(default=None, ge=0, decimal_places=2)
    price_list: Literal["usual", "retail", "wholesale"] = "usual"
    address: str | None = Field(default=None, max_length=2000)
    address_ar: str | None = Field(default=None, max_length=2000)
    city: str | None = Field(default=None, max_length=100)
    birthday_day: int | None = Field(default=None, ge=1, le=31)
    birthday_month: int | None = Field(default=None, ge=1, le=12)
    emirate: str | None = Field(default=None, max_length=30)
    jurisdiction: str | None = Field(default=None, max_length=30)
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    street_building: str | None = Field(default=None, max_length=2000)
    state_or_province: str | None = Field(default=None, max_length=100)
    legal_registration_type: str | None = Field(default=None, max_length=100)
    legal_registration_number: str | None = Field(default=None, max_length=100)
    issuing_authority: str | None = Field(default=None, max_length=200)
    passport_country_code: str | None = Field(default=None, min_length=2, max_length=2)
    e_invoicing_tin: str | None = Field(default=None, min_length=10, max_length=10)
    note: str | None = Field(default=None, max_length=4000)
    active: bool = True


class CustomerUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name | None = None
    name_ar: ArabicName | None = None
    customer_type: Literal["business", "individual"] | None = None
    contact_person: str | None = Field(default=None, max_length=200)
    contact_role: str | None = Field(default=None, max_length=200)
    phone: Phone | None = None
    alternate_phone: Phone | None = None
    email: EmailStr | None = None
    vat_trn: str | None = Field(default=None, min_length=15, max_length=15)
    currency: Currency | None = None
    payment_terms_days: int | None = Field(default=None, ge=0)
    credit_limit: Decimal | None = Field(default=None, ge=0, decimal_places=2)
    price_list: Literal["usual", "retail", "wholesale"] | None = None
    address: str | None = Field(default=None, max_length=2000)
    address_ar: str | None = Field(default=None, max_length=2000)
    city: str | None = Field(default=None, max_length=100)
    birthday_day: int | None = Field(default=None, ge=1, le=31)
    birthday_month: int | None = Field(default=None, ge=1, le=12)
    emirate: str | None = Field(default=None, max_length=30)
    jurisdiction: str | None = Field(default=None, max_length=30)
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    street_building: str | None = Field(default=None, max_length=2000)
    state_or_province: str | None = Field(default=None, max_length=100)
    legal_registration_type: str | None = Field(default=None, max_length=100)
    legal_registration_number: str | None = Field(default=None, max_length=100)
    issuing_authority: str | None = Field(default=None, max_length=200)
    passport_country_code: str | None = Field(default=None, min_length=2, max_length=2)
    e_invoicing_tin: str | None = Field(default=None, min_length=10, max_length=10)
    note: str | None = Field(default=None, max_length=4000)
    active: bool | None = None


class CustomerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    code: str
    name: str
    name_ar: str | None
    customer_type: str
    contact_person: str | None
    contact_role: str | None
    phone: str | None
    alternate_phone: str | None
    email: str | None
    vat_trn: str | None
    currency: str
    payment_terms_days: int
    credit_limit: Decimal | None
    price_list: str
    address: str | None
    address_ar: str | None
    city: str | None
    birthday_day: int | None
    birthday_month: int | None
    emirate: str | None
    jurisdiction: str | None
    country_code: str | None
    street_building: str | None
    state_or_province: str | None
    legal_registration_type: str | None
    legal_registration_number: str | None
    issuing_authority: str | None
    passport_country_code: str | None
    e_invoicing_tin: str | None
    note: str | None
    active: bool


class CustomerListResponse(BaseModel):
    items: list[CustomerResponse]
    total: int


class CustomerTransactionResponse(BaseModel):
    kind: Literal["quotation", "sales_order"]
    id: UUID
    number: str
    document_date: date
    status: str
    grand_total: Decimal


class CustomerTransactionListResponse(BaseModel):
    items: list[CustomerTransactionResponse]


class SalesLineCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: UUID
    quantity: Decimal = Field(gt=0, decimal_places=4)
    unit_price: Decimal = Field(ge=0, decimal_places=2)
    discount_percent: Decimal = Field(default=Decimal("0"), ge=0, le=100, decimal_places=2)


class SalesLineResponse(BaseModel):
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


class SalesQuotationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customer_id: UUID
    location_id: UUID
    quotation_date: date
    valid_until: date | None = None
    sales_channel: Literal["business", "store", "online"] = "business"
    customer_reference: str | None = Field(default=None, max_length=200)
    acquisition_source: str = "not_asked"
    campaign_code: str | None = Field(default=None, max_length=100)
    prices_include_tax: bool = True
    note: str | None = Field(default=None, max_length=4000)
    items: list[SalesLineCreate] = Field(min_length=1)


class SalesQuotationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    number: str
    customer_id: UUID
    location_id: UUID
    quotation_date: date
    valid_until: date | None
    sales_channel: str
    customer_reference: str | None
    acquisition_source: str
    campaign_code: str | None
    prices_include_tax: bool
    status: QuotationStatus
    note: str | None
    subtotal: Decimal
    discount_total: Decimal
    tax_total: Decimal
    grand_total: Decimal
    converted_order_id: UUID | None
    lines: list[SalesLineResponse] = []


class SalesQuotationListResponse(BaseModel):
    items: list[SalesQuotationResponse]
    total: int


class SalesOrderCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customer_id: UUID
    location_id: UUID
    order_date: date
    delivery_wanted_by: date | None = None
    customer_reference: str | None = Field(default=None, max_length=200)
    sales_channel: Literal["business", "store", "online"] = "business"
    acquisition_source: str = "not_asked"
    campaign_code: str | None = Field(default=None, max_length=100)
    prices_include_tax: bool = True
    note: str | None = Field(default=None, max_length=4000)
    items: list[SalesLineCreate] = Field(min_length=1)


class SalesOrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    number: str
    customer_id: UUID
    location_id: UUID
    order_date: date
    delivery_wanted_by: date | None
    customer_reference: str | None
    sales_channel: str
    acquisition_source: str
    campaign_code: str | None
    prices_include_tax: bool
    status: SalesOrderStatus
    note: str | None
    subtotal: Decimal
    discount_total: Decimal
    tax_total: Decimal
    grand_total: Decimal
    source_quotation_id: UUID | None
    lines: list[SalesLineResponse] = []


class SalesOrderListResponse(BaseModel):
    items: list[SalesOrderResponse]
    total: int


class SalesDeliveryLineCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: UUID
    quantity: Decimal = Field(gt=0, decimal_places=4)


class SalesDeliveryLineResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    product_id: UUID
    unit_id: UUID
    product_name: str
    sku: str | None
    unit_code: str
    quantity: Decimal


class SalesDeliveryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customer_id: UUID
    location_id: UUID
    order_id: UUID
    delivery_date: date
    time_slot: str | None = Field(default=None, max_length=100)
    driver_or_fitter: str | None = Field(default=None, max_length=200)
    delivery_address: str | None = Field(default=None, max_length=4000)
    note: str | None = Field(default=None, max_length=4000)
    items: list[SalesDeliveryLineCreate] = Field(min_length=1)


class SalesDeliveryUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    delivery_date: date | None = None
    time_slot: str | None = Field(default=None, max_length=100)
    driver_or_fitter: str | None = Field(default=None, max_length=200)
    delivery_address: str | None = Field(default=None, max_length=4000)
    note: str | None = Field(default=None, max_length=4000)
    items: list[SalesDeliveryLineCreate] | None = None


class SalesDeliveryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    number: str | None
    customer_id: UUID
    location_id: UUID
    order_id: UUID | None
    delivery_date: date
    time_slot: str | None
    driver_or_fitter: str | None
    delivery_address: str | None
    status: str
    note: str | None
    lines: list[SalesDeliveryLineResponse] = []


class SalesDeliveryListResponse(BaseModel):
    items: list[SalesDeliveryResponse]
    total: int


class SalesInvoiceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customer_id: UUID
    location_id: UUID
    order_id: UUID | None = None
    delivery_ids: list[UUID] = Field(default_factory=list)
    invoice_type: Literal["invoice", "advance_tax_invoice"] = "invoice"
    invoice_date: date
    due_date: date | None = None
    customer_reference: str | None = Field(default=None, max_length=200)
    prices_include_tax: bool = True
    note: str | None = Field(default=None, max_length=4000)
    items: list[SalesLineCreate] = Field(min_length=1)

    @model_validator(mode="after")
    def require_unique_deliveries(self) -> "SalesInvoiceCreate":
        if len(set(self.delivery_ids)) != len(self.delivery_ids):
            raise ValueError("Duplicate delivery IDs are not allowed")
        return self


class SalesInvoiceUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    invoice_date: date | None = None
    due_date: date | None = None
    customer_reference: str | None = Field(default=None, max_length=200)
    prices_include_tax: bool | None = None
    note: str | None = Field(default=None, max_length=4000)
    items: list[SalesLineCreate] | None = None


class SalesInvoiceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    number: str | None
    customer_id: UUID
    location_id: UUID
    order_id: UUID | None
    delivery_ids: list[UUID] = []
    invoice_type: str
    invoice_date: date
    due_date: date | None
    customer_reference: str | None
    prices_include_tax: bool
    status: str
    note: str | None
    subtotal: Decimal
    discount_total: Decimal
    tax_total: Decimal
    grand_total: Decimal
    lines: list[SalesLineResponse] = []


class SalesInvoiceListResponse(BaseModel):
    items: list[SalesInvoiceResponse]
    total: int


class SalesStatusAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: str


class SalesQuotationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customer_id: UUID | None = None
    location_id: UUID | None = None
    quotation_date: date | None = None
    valid_until: date | None = None
    sales_channel: Literal["business", "store", "online"] | None = None
    customer_reference: str | None = None
    acquisition_source: str | None = None
    campaign_code: str | None = None
    prices_include_tax: bool | None = None
    note: str | None = None
    items: list[SalesLineCreate] | None = Field(default=None, min_length=1)


class SalesOrderUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customer_id: UUID | None = None
    location_id: UUID | None = None
    order_date: date | None = None
    delivery_wanted_by: date | None = None
    customer_reference: str | None = None
    sales_channel: Literal["business", "store", "online"] | None = None
    acquisition_source: str | None = None
    campaign_code: str | None = None
    prices_include_tax: bool | None = None
    note: str | None = None
    items: list[SalesLineCreate] | None = Field(default=None, min_length=1)
