from uuid import UUID, uuid4

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from pos_api.db.models import Product, ProductBrand, ProductCategory, ProductUnit
from pos_api.schemas.catalog import (
    BrandCreate,
    BrandUpdate,
    CategoryCreate,
    CategoryUpdate,
    ProductCreate,
    ProductUpdate,
    UnitCreate,
    UnitUpdate,
)


def _ensure_name_available(session: Session, tenant_id: UUID, model, name: str, exclude_id=None):
    statement = select(model.id).where(
        model.tenant_id == tenant_id,
        func.lower(func.trim(model.name)) == name.lower().strip(),
    )
    if exclude_id is not None:
        statement = statement.where(model.id != exclude_id)
    if session.scalar(statement.limit(1)) is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Name already exists")


def _ensure_code_available(session: Session, tenant_id: UUID, code: str, exclude_id=None):
    statement = select(ProductUnit.id).where(
        ProductUnit.tenant_id == tenant_id,
        func.lower(func.trim(ProductUnit.code)) == code.lower().strip(),
    )
    if exclude_id is not None:
        statement = statement.where(ProductUnit.id != exclude_id)
    if session.scalar(statement.limit(1)) is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Unit code already exists")


def list_categories(session: Session, tenant_id: UUID) -> list[ProductCategory]:
    statement = (
        select(ProductCategory)
        .where(ProductCategory.tenant_id == tenant_id)
        .order_by(ProductCategory.name, ProductCategory.id)
    )
    return list(session.scalars(statement))


def create_category(session: Session, tenant_id: UUID, body: CategoryCreate) -> ProductCategory:
    _ensure_name_available(session, tenant_id, ProductCategory, body.name)
    category = ProductCategory(tenant_id=tenant_id, **body.model_dump())
    session.add(category)
    session.flush()
    return category


def update_category(session: Session, tenant_id: UUID, category_id: UUID, changes: CategoryUpdate):
    category = session.scalar(
        select(ProductCategory).where(
            ProductCategory.id == category_id,
            ProductCategory.tenant_id == tenant_id,
        )
    )
    if category is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found")
    values = changes.model_dump(exclude_unset=True)
    if "name" in values:
        _ensure_name_available(
            session, tenant_id, ProductCategory, values["name"], exclude_id=category_id
        )
    for field, value in values.items():
        setattr(category, field, value)
    session.flush()
    return category


def list_brands(session: Session, tenant_id: UUID) -> list[ProductBrand]:
    statement = (
        select(ProductBrand)
        .where(ProductBrand.tenant_id == tenant_id)
        .order_by(ProductBrand.name, ProductBrand.id)
    )
    return list(session.scalars(statement))


def create_brand(session: Session, tenant_id: UUID, body: BrandCreate) -> ProductBrand:
    _ensure_name_available(session, tenant_id, ProductBrand, body.name)
    brand = ProductBrand(tenant_id=tenant_id, **body.model_dump())
    session.add(brand)
    session.flush()
    return brand


def update_brand(session: Session, tenant_id: UUID, brand_id: UUID, changes: BrandUpdate):
    brand = session.scalar(
        select(ProductBrand).where(
            ProductBrand.id == brand_id,
            ProductBrand.tenant_id == tenant_id,
        )
    )
    if brand is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Brand not found")
    values = changes.model_dump(exclude_unset=True)
    if "name" in values:
        _ensure_name_available(
            session, tenant_id, ProductBrand, values["name"], exclude_id=brand_id
        )
    for field, value in values.items():
        setattr(brand, field, value)
    session.flush()
    return brand


def list_units(session: Session, tenant_id: UUID) -> list[ProductUnit]:
    statement = (
        select(ProductUnit)
        .where(ProductUnit.tenant_id == tenant_id)
        .order_by(ProductUnit.name, ProductUnit.id)
    )
    return list(session.scalars(statement))


def create_unit(session: Session, tenant_id: UUID, body: UnitCreate) -> ProductUnit:
    _ensure_code_available(session, tenant_id, body.code)
    unit = ProductUnit(tenant_id=tenant_id, **body.model_dump())
    session.add(unit)
    session.flush()
    return unit


def update_unit(session: Session, tenant_id: UUID, unit_id: UUID, changes: UnitUpdate):
    unit = session.scalar(
        select(ProductUnit).where(
            ProductUnit.id == unit_id,
            ProductUnit.tenant_id == tenant_id,
        )
    )
    if unit is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unit not found")
    values = changes.model_dump(exclude_unset=True)
    if "code" in values:
        _ensure_code_available(session, tenant_id, values["code"], exclude_id=unit_id)
    for field, value in values.items():
        setattr(unit, field, value)
    session.flush()
    return unit


def _ensure_relation(session: Session, tenant_id: UUID, model, record_id: UUID | None):
    if record_id is None:
        return
    record = session.scalar(
        select(model).where(model.id == record_id, model.tenant_id == tenant_id)
    )
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Related master record not found",
        )


def _ensure_product_unique(
    session: Session,
    tenant_id: UUID,
    *,
    sku: str | None,
    barcode: str | None,
    exclude_product_id: UUID | None = None,
) -> None:
    for field_name, value in (("SKU", sku), ("Barcode", barcode)):
        if value is None or not value.strip():
            continue
        statement = select(Product.id).where(
            Product.tenant_id == tenant_id,
            func.lower(func.trim(getattr(Product, field_name.lower()))) == value.lower().strip(),
        )
        if exclude_product_id is not None:
            statement = statement.where(Product.id != exclude_product_id)
        if session.scalar(statement.limit(1)) is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"{field_name} already exists",
            )


def create_product(session: Session, tenant_id: UUID, body: ProductCreate) -> Product:
    _ensure_relation(session, tenant_id, ProductCategory, body.category_id)
    _ensure_relation(session, tenant_id, ProductBrand, body.brand_id)
    _ensure_relation(session, tenant_id, ProductUnit, body.unit_id)
    _ensure_product_unique(session, tenant_id, sku=body.sku, barcode=body.barcode)
    values = body.model_dump()
    if not values["sku"]:
        values["sku"] = f"P-{uuid4().hex[:8].upper()}"
    if not values["barcode"]:
        values["barcode"] = None
    product = Product(tenant_id=tenant_id, **values)
    session.add(product)
    session.flush()
    return product


def get_product(session: Session, tenant_id: UUID, product_id: UUID) -> Product:
    product = session.scalar(
        select(Product).where(
            Product.id == product_id,
            Product.tenant_id == tenant_id,
        )
    )
    if product is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    return product


def list_products(
    session: Session,
    tenant_id: UUID,
    *,
    search: str | None,
    category_id: UUID | None,
    brand_id: UUID | None,
    active: bool | None,
    offset: int,
    limit: int,
) -> tuple[list[Product], int]:
    statement = select(Product).where(Product.tenant_id == tenant_id)
    if search:
        pattern = f"%{search.strip()}%"
        statement = statement.where(
            or_(
                Product.name.ilike(pattern),
                Product.sku.ilike(pattern),
                Product.barcode.ilike(pattern),
            )
        )
    if category_id is not None:
        statement = statement.where(Product.category_id == category_id)
    if brand_id is not None:
        statement = statement.where(Product.brand_id == brand_id)
    if active is not None:
        statement = statement.where(Product.active.is_(active))
    count = session.scalar(select(func.count()).select_from(statement.subquery()))
    items = list(
        session.scalars(statement.order_by(Product.name, Product.id).offset(offset).limit(limit))
    )
    return items, count or 0


def update_product(
    session: Session,
    tenant_id: UUID,
    product_id: UUID,
    changes: ProductUpdate,
) -> Product:
    product = get_product(session, tenant_id, product_id)
    values = changes.model_dump(exclude_unset=True)
    if "category_id" in values:
        _ensure_relation(session, tenant_id, ProductCategory, values["category_id"])
    if "brand_id" in values:
        _ensure_relation(session, tenant_id, ProductBrand, values["brand_id"])
    if "unit_id" in values:
        _ensure_relation(session, tenant_id, ProductUnit, values["unit_id"])
    sku = values.get("sku", product.sku)
    barcode = values.get("barcode", product.barcode)
    _ensure_product_unique(
        session,
        tenant_id,
        sku=sku,
        barcode=barcode,
        exclude_product_id=product_id,
    )
    for field, value in values.items():
        setattr(product, field, value)
    session.flush()
    return product
