from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from pos_api.db.base import Base


class Customer(Base):
    __tablename__ = "customer"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        CheckConstraint(
            "customer_type IN ('business', 'individual')",
            name="ck_customer_type",
        ),
        CheckConstraint(
            "vat_trn IS NULL OR length(vat_trn) = 15",
            name="ck_customer_vat_trn_length",
        ),
        CheckConstraint(
            "currency IN ('AED', 'SAR', 'USD')",
            name="ck_customer_currency",
        ),
        CheckConstraint("payment_terms_days >= 0", name="ck_customer_payment_terms_days"),
        CheckConstraint(
            "credit_limit IS NULL OR credit_limit >= 0",
            name="ck_customer_credit_limit",
        ),
        CheckConstraint(
            "birthday_day IS NULL OR birthday_day BETWEEN 1 AND 31",
            name="ck_customer_birthday_day",
        ),
        Index("ix_customer_tenant_id", "tenant_id"),
        Index(
            "uq_customer_tenant_code_ci",
            "tenant_id",
            text("lower(trim(code))"),
            unique=True,
        ),
        Index(
            "uq_customer_tenant_name_ci",
            "tenant_id",
            text("lower(trim(name))"),
            unique=True,
        ),
        Index(
            "uq_customer_tenant_phone_ci",
            "tenant_id",
            text("lower(trim(phone))"),
            unique=True,
            postgresql_where=text("phone IS NOT NULL AND trim(phone) <> ''"),
        ),
        Index(
            "uq_customer_tenant_email_ci",
            "tenant_id",
            text("lower(trim(email))"),
            unique=True,
            postgresql_where=text("email IS NOT NULL AND trim(email) <> ''"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False
    )
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    name_ar: Mapped[str | None] = mapped_column(Text)
    customer_type: Mapped[str] = mapped_column(String(20), nullable=False, default="business")
    contact_person: Mapped[str | None] = mapped_column(String(200))
    contact_role: Mapped[str | None] = mapped_column(String(200))
    phone: Mapped[str | None] = mapped_column(String(50))
    alternate_phone: Mapped[str | None] = mapped_column(String(50))
    email: Mapped[str | None] = mapped_column(Text)
    vat_trn: Mapped[str | None] = mapped_column(String(15))
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="AED")
    payment_terms_days: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    credit_limit: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    price_list: Mapped[str] = mapped_column(String(40), nullable=False, default="usual")
    address: Mapped[str | None] = mapped_column(Text)
    address_ar: Mapped[str | None] = mapped_column(Text)
    city: Mapped[str | None] = mapped_column(String(100))
    birthday_day: Mapped[int | None] = mapped_column(Integer)
    birthday_month: Mapped[int | None] = mapped_column(Integer)
    emirate: Mapped[str | None] = mapped_column(String(30))
    jurisdiction: Mapped[str | None] = mapped_column(String(30))
    country_code: Mapped[str | None] = mapped_column(String(2))
    street_building: Mapped[str | None] = mapped_column(Text)
    state_or_province: Mapped[str | None] = mapped_column(String(100))
    legal_registration_type: Mapped[str | None] = mapped_column(String(100))
    legal_registration_number: Mapped[str | None] = mapped_column(String(100))
    issuing_authority: Mapped[str | None] = mapped_column(String(200))
    passport_country_code: Mapped[str | None] = mapped_column(String(2))
    e_invoicing_tin: Mapped[str | None] = mapped_column(String(10))
    note: Mapped[str | None] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class SalesQuotation(Base):
    __tablename__ = "sales_quotation"
    __table_args__ = (
        ForeignKeyConstraint(
            ("tenant_id", "customer_id"),
            ("customer.tenant_id", "customer.id"),
        ),
        ForeignKeyConstraint(
            ("tenant_id", "location_id"),
            ("business_location.tenant_id", "business_location.id"),
        ),
        ForeignKeyConstraint(
            ("tenant_id", "converted_order_id"),
            ("sales_order.tenant_id", "sales_order.id"),
        ),
        UniqueConstraint("tenant_id", "id"),
        CheckConstraint(
            "status IN ('draft', 'sent', 'accepted', 'declined', 'turned_into_order', 'cancelled')",
            name="ck_sales_quotation_status",
        ),
        CheckConstraint("subtotal >= 0", name="ck_sales_quotation_subtotal"),
        CheckConstraint("discount_total >= 0", name="ck_sales_quotation_discount_total"),
        CheckConstraint("tax_total >= 0", name="ck_sales_quotation_tax_total"),
        CheckConstraint("grand_total >= 0", name="ck_sales_quotation_grand_total"),
        Index("ix_sales_quotation_tenant_id", "tenant_id"),
        Index("ix_sales_quotation_customer_id", "customer_id"),
        Index("ix_sales_quotation_location_id", "location_id"),
        Index(
            "uq_sales_quotation_tenant_number_ci",
            "tenant_id",
            text("lower(trim(number))"),
            unique=True,
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False
    )
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("customer.id", ondelete="RESTRICT"), nullable=False
    )
    location_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("business_location.id", ondelete="RESTRICT"),
        nullable=False,
    )
    number: Mapped[str] = mapped_column(String(40), nullable=False)
    quotation_date: Mapped[date] = mapped_column(Date, nullable=False)
    valid_until: Mapped[date | None] = mapped_column(Date)
    sales_channel: Mapped[str] = mapped_column(String(30), nullable=False, default="business")
    customer_reference: Mapped[str | None] = mapped_column(String(200))
    acquisition_source: Mapped[str] = mapped_column(String(40), nullable=False, default="not_asked")
    campaign_code: Mapped[str | None] = mapped_column(String(100))
    prices_include_tax: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="draft")
    note: Mapped[str | None] = mapped_column(Text)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False)
    discount_total: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False)
    tax_total: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False)
    grand_total: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False)
    converted_order_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    created_by: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("user_account.id", ondelete="RESTRICT"), nullable=False
    )
    updated_by: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("user_account.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
    lines: Mapped[list["SalesQuotationLine"]] = relationship(
        back_populates="quotation",
        cascade="all, delete-orphan",
        foreign_keys="[SalesQuotationLine.quotation_id]",
    )


class SalesQuotationLine(Base):
    __tablename__ = "sales_quotation_line"
    __table_args__ = (
        ForeignKeyConstraint(
            ("tenant_id", "quotation_id"),
            ("sales_quotation.tenant_id", "sales_quotation.id"),
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ("tenant_id", "product_id"),
            ("product.tenant_id", "product.id"),
        ),
        ForeignKeyConstraint(
            ("tenant_id", "unit_id"),
            ("product_unit.tenant_id", "product_unit.id"),
        ),
        CheckConstraint("quantity > 0", name="ck_sales_quotation_line_quantity"),
        CheckConstraint("unit_price >= 0", name="ck_sales_quotation_line_unit_price"),
        CheckConstraint(
            "discount_percent >= 0 AND discount_percent <= 100",
            name="ck_sales_quotation_line_discount",
        ),
        CheckConstraint("tax_amount >= 0", name="ck_sales_quotation_line_tax"),
        CheckConstraint("line_total >= 0", name="ck_sales_quotation_line_total"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False
    )
    quotation_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("sales_quotation.id", ondelete="CASCADE"),
        nullable=False,
    )
    product_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("product.id", ondelete="RESTRICT"), nullable=False
    )
    unit_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("product_unit.id", ondelete="RESTRICT"), nullable=False
    )
    product_name: Mapped[str] = mapped_column(Text, nullable=False)
    sku: Mapped[str | None] = mapped_column(String(80))
    unit_code: Mapped[str] = mapped_column(String(20), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(16, 4), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False)
    discount_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    vat_code: Mapped[str | None] = mapped_column(String(2))
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False)
    quotation: Mapped[SalesQuotation] = relationship(
        back_populates="lines",
        foreign_keys="[SalesQuotationLine.quotation_id]",
    )


class SalesOrder(Base):
    __tablename__ = "sales_order"
    __table_args__ = (
        ForeignKeyConstraint(
            ("tenant_id", "customer_id"),
            ("customer.tenant_id", "customer.id"),
        ),
        ForeignKeyConstraint(
            ("tenant_id", "location_id"),
            ("business_location.tenant_id", "business_location.id"),
        ),
        UniqueConstraint("tenant_id", "id"),
        CheckConstraint(
            "status IN ('draft', 'waiting_for_approval', 'confirmed', "
            "'partly_delivered', 'delivered', 'closed', 'cancelled')",
            name="ck_sales_order_status",
        ),
        CheckConstraint("subtotal >= 0", name="ck_sales_order_subtotal"),
        CheckConstraint("discount_total >= 0", name="ck_sales_order_discount_total"),
        CheckConstraint("tax_total >= 0", name="ck_sales_order_tax_total"),
        CheckConstraint("grand_total >= 0", name="ck_sales_order_grand_total"),
        Index("ix_sales_order_tenant_id", "tenant_id"),
        Index("ix_sales_order_customer_id", "customer_id"),
        Index("ix_sales_order_location_id", "location_id"),
        Index(
            "uq_sales_order_tenant_number_ci",
            "tenant_id",
            text("lower(trim(number))"),
            unique=True,
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False
    )
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("customer.id", ondelete="RESTRICT"), nullable=False
    )
    location_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("business_location.id", ondelete="RESTRICT"),
        nullable=False,
    )
    number: Mapped[str] = mapped_column(String(40), nullable=False)
    order_date: Mapped[date] = mapped_column(Date, nullable=False)
    delivery_wanted_by: Mapped[date | None] = mapped_column(Date)
    customer_reference: Mapped[str | None] = mapped_column(String(200))
    sales_channel: Mapped[str] = mapped_column(String(30), nullable=False, default="business")
    acquisition_source: Mapped[str] = mapped_column(String(40), nullable=False, default="not_asked")
    campaign_code: Mapped[str | None] = mapped_column(String(100))
    prices_include_tax: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="draft")
    note: Mapped[str | None] = mapped_column(Text)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False)
    discount_total: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False)
    tax_total: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False)
    grand_total: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False)
    source_quotation_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    created_by: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("user_account.id", ondelete="RESTRICT"), nullable=False
    )
    updated_by: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("user_account.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
    lines: Mapped[list["SalesOrderLine"]] = relationship(
        back_populates="sales_order",
        cascade="all, delete-orphan",
        foreign_keys="[SalesOrderLine.order_id]",
    )


class SalesOrderLine(Base):
    __tablename__ = "sales_order_line"
    __table_args__ = (
        ForeignKeyConstraint(
            ("tenant_id", "order_id"),
            ("sales_order.tenant_id", "sales_order.id"),
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ("tenant_id", "product_id"),
            ("product.tenant_id", "product.id"),
        ),
        ForeignKeyConstraint(
            ("tenant_id", "unit_id"),
            ("product_unit.tenant_id", "product_unit.id"),
        ),
        CheckConstraint("quantity > 0", name="ck_sales_order_line_quantity"),
        CheckConstraint("unit_price >= 0", name="ck_sales_order_line_unit_price"),
        CheckConstraint(
            "discount_percent >= 0 AND discount_percent <= 100",
            name="ck_sales_order_line_discount",
        ),
        CheckConstraint("tax_amount >= 0", name="ck_sales_order_line_tax"),
        CheckConstraint("line_total >= 0", name="ck_sales_order_line_total"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False
    )
    order_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("sales_order.id", ondelete="CASCADE"),
        nullable=False,
    )
    product_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("product.id", ondelete="RESTRICT"), nullable=False
    )
    unit_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("product_unit.id", ondelete="RESTRICT"), nullable=False
    )
    product_name: Mapped[str] = mapped_column(Text, nullable=False)
    sku: Mapped[str | None] = mapped_column(String(80))
    unit_code: Mapped[str] = mapped_column(String(20), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(16, 4), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False)
    discount_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    vat_code: Mapped[str | None] = mapped_column(String(2))
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False)
    sales_order: Mapped[SalesOrder] = relationship(
        back_populates="lines",
        foreign_keys="[SalesOrderLine.order_id]",
    )


class SalesDelivery(Base):
    __tablename__ = "sales_delivery"
    __table_args__ = (
        ForeignKeyConstraint(
            ("tenant_id", "customer_id"),
            ("customer.tenant_id", "customer.id"),
        ),
        ForeignKeyConstraint(
            ("tenant_id", "location_id"),
            ("business_location.tenant_id", "business_location.id"),
        ),
        ForeignKeyConstraint(
            ("tenant_id", "order_id"),
            ("sales_order.tenant_id", "sales_order.id"),
        ),
        UniqueConstraint("tenant_id", "id"),
        CheckConstraint(
            "status IN ('draft', 'scheduled', 'posted', 'cancelled')",
            name="ck_sales_delivery_status",
        ),
        Index("ix_sales_delivery_tenant_id", "tenant_id"),
        Index("ix_sales_delivery_customer_id", "customer_id"),
        Index("ix_sales_delivery_location_id", "location_id"),
        Index("ix_sales_delivery_order_id", "order_id"),
        Index(
            "uq_sales_delivery_tenant_number_ci",
            "tenant_id",
            text("lower(trim(number))"),
            unique=True,
            postgresql_where=text("number IS NOT NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False
    )
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("customer.id", ondelete="RESTRICT"), nullable=False
    )
    location_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("business_location.id", ondelete="RESTRICT"),
        nullable=False,
    )
    order_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    number: Mapped[str | None] = mapped_column(String(40))
    delivery_date: Mapped[date] = mapped_column(Date, nullable=False)
    time_slot: Mapped[str | None] = mapped_column(String(100))
    driver_or_fitter: Mapped[str | None] = mapped_column(String(200))
    delivery_address: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    note: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("user_account.id", ondelete="RESTRICT"), nullable=False
    )
    updated_by: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("user_account.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
    lines: Mapped[list["SalesDeliveryLine"]] = relationship(
        back_populates="delivery",
        cascade="all, delete-orphan",
        foreign_keys="[SalesDeliveryLine.delivery_id]",
    )


class SalesDeliveryLine(Base):
    __tablename__ = "sales_delivery_line"
    __table_args__ = (
        ForeignKeyConstraint(
            ("tenant_id", "delivery_id"),
            ("sales_delivery.tenant_id", "sales_delivery.id"),
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ("tenant_id", "product_id"),
            ("product.tenant_id", "product.id"),
        ),
        ForeignKeyConstraint(
            ("tenant_id", "unit_id"),
            ("product_unit.tenant_id", "product_unit.id"),
        ),
        CheckConstraint("quantity > 0", name="ck_sales_delivery_line_quantity"),
        Index("ix_sales_delivery_line_delivery_id", "delivery_id"),
        Index("ix_sales_delivery_line_product_id", "product_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False
    )
    delivery_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("sales_delivery.id", ondelete="CASCADE"),
        nullable=False,
    )
    product_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("product.id", ondelete="RESTRICT"), nullable=False
    )
    unit_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("product_unit.id", ondelete="RESTRICT"), nullable=False
    )
    product_name: Mapped[str] = mapped_column(Text, nullable=False)
    sku: Mapped[str | None] = mapped_column(String(80))
    unit_code: Mapped[str] = mapped_column(String(20), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(16, 4), nullable=False)
    delivery: Mapped[SalesDelivery] = relationship(
        back_populates="lines",
        foreign_keys="[SalesDeliveryLine.delivery_id]",
    )


class SalesInvoice(Base):
    __tablename__ = "sales_invoice"
    __table_args__ = (
        ForeignKeyConstraint(
            ("tenant_id", "customer_id"),
            ("customer.tenant_id", "customer.id"),
        ),
        ForeignKeyConstraint(
            ("tenant_id", "location_id"),
            ("business_location.tenant_id", "business_location.id"),
        ),
        ForeignKeyConstraint(
            ("tenant_id", "order_id"),
            ("sales_order.tenant_id", "sales_order.id"),
        ),
        UniqueConstraint("tenant_id", "id"),
        CheckConstraint(
            "invoice_type IN ('invoice', 'advance_tax_invoice', 'credit_note', 'debit_note')",
            name="ck_sales_invoice_type",
        ),
        CheckConstraint(
            "status IN ('draft', 'posted', 'cancelled')",
            name="ck_sales_invoice_status",
        ),
        CheckConstraint("subtotal >= 0", name="ck_sales_invoice_subtotal"),
        CheckConstraint("discount_total >= 0", name="ck_sales_invoice_discount_total"),
        CheckConstraint("tax_total >= 0", name="ck_sales_invoice_tax_total"),
        CheckConstraint("grand_total >= 0", name="ck_sales_invoice_grand_total"),
        Index("ix_sales_invoice_tenant_id", "tenant_id"),
        Index("ix_sales_invoice_customer_id", "customer_id"),
        Index("ix_sales_invoice_location_id", "location_id"),
        Index("ix_sales_invoice_order_id", "order_id"),
        Index(
            "uq_sales_invoice_tenant_number_ci",
            "tenant_id",
            text("lower(trim(number))"),
            unique=True,
            postgresql_where=text("number IS NOT NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False
    )
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("customer.id", ondelete="RESTRICT"), nullable=False
    )
    location_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("business_location.id", ondelete="RESTRICT"),
        nullable=False,
    )
    order_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    number: Mapped[str | None] = mapped_column(String(40))
    invoice_type: Mapped[str] = mapped_column(String(30), nullable=False, default="invoice")
    invoice_date: Mapped[date] = mapped_column(Date, nullable=False)
    due_date: Mapped[date | None] = mapped_column(Date)
    customer_reference: Mapped[str | None] = mapped_column(String(200))
    prices_include_tax: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    note: Mapped[str | None] = mapped_column(Text)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False)
    discount_total: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False)
    tax_total: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False)
    grand_total: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False)
    created_by: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("user_account.id", ondelete="RESTRICT"), nullable=False
    )
    updated_by: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("user_account.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
    lines: Mapped[list["SalesInvoiceLine"]] = relationship(
        back_populates="invoice",
        cascade="all, delete-orphan",
        foreign_keys="[SalesInvoiceLine.invoice_id]",
    )
    deliveries: Mapped[list["SalesInvoiceDelivery"]] = relationship(
        back_populates="invoice",
        cascade="all, delete-orphan",
        foreign_keys="[SalesInvoiceDelivery.invoice_id]",
    )

    @property
    def delivery_ids(self) -> list[UUID]:
        return [delivery.delivery_id for delivery in self.deliveries]


class SalesInvoiceLine(Base):
    __tablename__ = "sales_invoice_line"
    __table_args__ = (
        ForeignKeyConstraint(
            ("tenant_id", "invoice_id"),
            ("sales_invoice.tenant_id", "sales_invoice.id"),
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ("tenant_id", "product_id"),
            ("product.tenant_id", "product.id"),
        ),
        ForeignKeyConstraint(
            ("tenant_id", "unit_id"),
            ("product_unit.tenant_id", "product_unit.id"),
        ),
        CheckConstraint("quantity > 0", name="ck_sales_invoice_line_quantity"),
        CheckConstraint("unit_price >= 0", name="ck_sales_invoice_line_unit_price"),
        CheckConstraint(
            "discount_percent >= 0 AND discount_percent <= 100",
            name="ck_sales_invoice_line_discount",
        ),
        CheckConstraint("tax_amount >= 0", name="ck_sales_invoice_line_tax"),
        CheckConstraint("line_total >= 0", name="ck_sales_invoice_line_total"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False
    )
    invoice_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("sales_invoice.id", ondelete="CASCADE"),
        nullable=False,
    )
    product_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("product.id", ondelete="RESTRICT"), nullable=False
    )
    unit_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("product_unit.id", ondelete="RESTRICT"), nullable=False
    )
    product_name: Mapped[str] = mapped_column(Text, nullable=False)
    sku: Mapped[str | None] = mapped_column(String(80))
    unit_code: Mapped[str] = mapped_column(String(20), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(16, 4), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False)
    discount_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    vat_code: Mapped[str | None] = mapped_column(String(2))
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False)
    invoice: Mapped[SalesInvoice] = relationship(
        back_populates="lines",
        foreign_keys="[SalesInvoiceLine.invoice_id]",
    )


class SalesInvoiceDelivery(Base):
    __tablename__ = "sales_invoice_delivery"
    __table_args__ = (
        ForeignKeyConstraint(
            ("tenant_id", "invoice_id"),
            ("sales_invoice.tenant_id", "sales_invoice.id"),
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ("tenant_id", "delivery_id"),
            ("sales_delivery.tenant_id", "sales_delivery.id"),
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "invoice_id", "delivery_id"),
        Index("ix_sales_invoice_delivery_invoice_id", "invoice_id"),
        Index("ix_sales_invoice_delivery_delivery_id", "delivery_id"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), primary_key=True
    )
    invoice_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("sales_invoice.id", ondelete="CASCADE"),
        primary_key=True,
    )
    delivery_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("sales_delivery.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    invoice: Mapped[SalesInvoice] = relationship(
        back_populates="deliveries",
        foreign_keys="[SalesInvoiceDelivery.invoice_id]",
    )
