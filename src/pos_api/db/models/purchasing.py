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


class Supplier(Base):
    __tablename__ = "supplier"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        CheckConstraint(
            "vat_trn IS NULL OR length(vat_trn) = 15",
            name="ck_supplier_vat_trn_length",
        ),
        CheckConstraint(
            "payment_terms_days >= 0",
            name="ck_supplier_payment_terms_days",
        ),
        CheckConstraint(
            "delivery_time_days IS NULL OR delivery_time_days >= 0",
            name="ck_supplier_delivery_time_days",
        ),
        CheckConstraint(
            "currency IN ('AED', 'SAR', 'USD')",
            name="ck_supplier_currency",
        ),
        Index("ix_supplier_tenant_id", "tenant_id"),
        Index(
            "uq_supplier_tenant_code_ci",
            "tenant_id",
            text("lower(trim(code))"),
            unique=True,
        ),
        Index(
            "uq_supplier_tenant_name_ci",
            "tenant_id",
            text("lower(trim(name))"),
            unique=True,
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False
    )
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    name_ar: Mapped[str | None] = mapped_column(Text)
    phone: Mapped[str | None] = mapped_column(String(50))
    email: Mapped[str | None] = mapped_column(Text)
    vat_trn: Mapped[str | None] = mapped_column(String(15))
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="AED")
    payment_terms_days: Mapped[int] = mapped_column(
        Integer, nullable=False, default=30, server_default=text("30")
    )
    delivery_time_days: Mapped[int | None] = mapped_column(Integer)
    address: Mapped[str | None] = mapped_column(Text)
    address_ar: Mapped[str | None] = mapped_column(Text)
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


class PurchaseOrder(Base):
    __tablename__ = "purchase_order"
    __table_args__ = (
        ForeignKeyConstraint(
            ("tenant_id", "supplier_id"),
            ("supplier.tenant_id", "supplier.id"),
        ),
        ForeignKeyConstraint(
            ("tenant_id", "location_id"),
            ("business_location.tenant_id", "business_location.id"),
        ),
        UniqueConstraint("tenant_id", "id"),
        CheckConstraint(
            "status IN ('draft', 'waiting_for_approval', 'approved', 'sent', "
            "'partly_received', 'received', 'closed', 'cancelled')",
            name="ck_purchase_order_status",
        ),
        CheckConstraint("subtotal >= 0", name="ck_purchase_order_subtotal"),
        CheckConstraint("discount_total >= 0", name="ck_purchase_order_discount_total"),
        CheckConstraint("tax_total >= 0", name="ck_purchase_order_tax_total"),
        CheckConstraint("grand_total >= 0", name="ck_purchase_order_grand_total"),
        Index("ix_purchase_order_tenant_id", "tenant_id"),
        Index("ix_purchase_order_supplier_id", "supplier_id"),
        Index("ix_purchase_order_location_id", "location_id"),
        Index(
            "uq_purchase_order_tenant_number_ci",
            "tenant_id",
            text("lower(trim(number))"),
            unique=True,
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False
    )
    supplier_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("supplier.id", ondelete="RESTRICT"), nullable=False
    )
    location_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("business_location.id", ondelete="RESTRICT"),
        nullable=False,
    )
    number: Mapped[str] = mapped_column(String(40), nullable=False)
    order_date: Mapped[date] = mapped_column(Date, nullable=False)
    expected_date: Mapped[date | None] = mapped_column(Date)
    supplier_reference: Mapped[str | None] = mapped_column(String(200))
    prices_include_tax: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="draft")
    note: Mapped[str | None] = mapped_column(Text)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False, default=Decimal("0"))
    discount_total: Mapped[Decimal] = mapped_column(
        Numeric(16, 2), nullable=False, default=Decimal("0")
    )
    tax_total: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False, default=Decimal("0"))
    grand_total: Mapped[Decimal] = mapped_column(
        Numeric(16, 2), nullable=False, default=Decimal("0")
    )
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

    items: Mapped[list["PurchaseOrderItem"]] = relationship(
        back_populates="purchase_order",
        cascade="all, delete-orphan",
        foreign_keys="[PurchaseOrderItem.purchase_order_id]",
    )


class PurchaseOrderItem(Base):
    __tablename__ = "purchase_order_item"
    __table_args__ = (
        ForeignKeyConstraint(
            ("tenant_id", "purchase_order_id"),
            ("purchase_order.tenant_id", "purchase_order.id"),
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
        CheckConstraint("quantity > 0", name="ck_purchase_order_item_quantity"),
        CheckConstraint("unit_price >= 0", name="ck_purchase_order_item_unit_price"),
        CheckConstraint(
            "discount_percent >= 0 AND discount_percent <= 100",
            name="ck_purchase_order_item_discount",
        ),
        CheckConstraint("tax_amount >= 0", name="ck_purchase_order_item_tax_amount"),
        CheckConstraint("line_total >= 0", name="ck_purchase_order_item_line_total"),
        Index("ix_purchase_order_item_order_id", "purchase_order_id"),
        Index("ix_purchase_order_item_product_id", "product_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False
    )
    purchase_order_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("purchase_order.id", ondelete="CASCADE"), nullable=False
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
    discount_percent: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("0")
    )
    vat_code: Mapped[str | None] = mapped_column(String(2))
    tax_amount: Mapped[Decimal] = mapped_column(
        Numeric(16, 2), nullable=False, default=Decimal("0")
    )
    line_total: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False)
    purchase_order: Mapped[PurchaseOrder] = relationship(
        back_populates="items",
        foreign_keys="[PurchaseOrderItem.purchase_order_id]",
    )
