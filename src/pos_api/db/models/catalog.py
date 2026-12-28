from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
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
from sqlalchemy.orm import Mapped, mapped_column

from pos_api.db.base import Base


class ProductCategory(Base):
    __tablename__ = "product_category"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        Index("ix_product_category_tenant_id", "tenant_id"),
        Index(
            "uq_product_category_tenant_name_ci",
            "tenant_id",
            text("lower(trim(name))"),
            unique=True,
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    name_ar: Mapped[str | None] = mapped_column(Text)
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


class ProductBrand(Base):
    __tablename__ = "product_brand"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        Index("ix_product_brand_tenant_id", "tenant_id"),
        Index(
            "uq_product_brand_tenant_name_ci",
            "tenant_id",
            text("lower(trim(name))"),
            unique=True,
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    name_ar: Mapped[str | None] = mapped_column(Text)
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


class ProductUnit(Base):
    __tablename__ = "product_unit"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        CheckConstraint("decimals >= 0 AND decimals <= 3", name="ck_product_unit_decimals"),
        Index("ix_product_unit_tenant_id", "tenant_id"),
        Index(
            "uq_product_unit_tenant_code_ci",
            "tenant_id",
            text("lower(trim(code))"),
            unique=True,
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    code: Mapped[str] = mapped_column(String(20), nullable=False)
    name_ar: Mapped[str | None] = mapped_column(Text)
    decimals: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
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


class Product(Base):
    __tablename__ = "product"
    __table_args__ = (
        ForeignKeyConstraint(
            ("tenant_id", "category_id"),
            ("product_category.tenant_id", "product_category.id"),
        ),
        ForeignKeyConstraint(
            ("tenant_id", "brand_id"),
            ("product_brand.tenant_id", "product_brand.id"),
        ),
        ForeignKeyConstraint(
            ("tenant_id", "unit_id"),
            ("product_unit.tenant_id", "product_unit.id"),
        ),
        CheckConstraint(
            "product_type IN ('stocked', 'service')",
            name="ck_product_type",
        ),
        CheckConstraint(
            "track_type IN ('quantity', 'batch')",
            name="ck_product_track_type",
        ),
        CheckConstraint(
            "vat_code IS NULL OR vat_code IN ('EX', 'OS', 'RC', 'SR', 'ZR')",
            name="ck_product_vat_code",
        ),
        CheckConstraint("selling_price >= 0", name="ck_product_selling_price"),
        UniqueConstraint("tenant_id", "id"),
        Index("ix_product_tenant_id", "tenant_id"),
        Index("ix_product_category_id", "category_id"),
        Index("ix_product_brand_id", "brand_id"),
        Index("ix_product_unit_id", "unit_id"),
        Index(
            "uq_product_tenant_sku_ci",
            "tenant_id",
            text("lower(trim(sku))"),
            unique=True,
            postgresql_where=text("sku IS NOT NULL AND trim(sku) <> ''"),
        ),
        Index(
            "uq_product_tenant_barcode_ci",
            "tenant_id",
            text("lower(trim(barcode))"),
            unique=True,
            postgresql_where=text("barcode IS NOT NULL AND trim(barcode) <> ''"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenant.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    name_ar: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    sku: Mapped[str | None] = mapped_column(String(80))
    barcode: Mapped[str | None] = mapped_column(String(80))
    category_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("product_category.id", ondelete="RESTRICT"),
    )
    brand_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("product_brand.id", ondelete="RESTRICT"),
    )
    unit_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("product_unit.id", ondelete="RESTRICT"),
        nullable=False,
    )
    selling_price: Mapped[Decimal] = mapped_column(
        Numeric(16, 2), nullable=False, default=Decimal("0"), server_default=text("0")
    )
    vat_code: Mapped[str | None] = mapped_column(String(2))
    product_type: Mapped[str] = mapped_column(String(20), nullable=False, default="stocked")
    track_type: Mapped[str] = mapped_column(String(20), nullable=False, default="quantity")
    track_expiry: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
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
