from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from pos_api.db.models import (
    BusinessLocation,
    Product,
    ProductUnit,
    PurchaseOrder,
    PurchaseOrderItem,
    Supplier,
)
from pos_api.schemas.purchasing import (
    PurchaseOrderCreate,
    PurchaseOrderItemCreate,
    PurchaseOrderUpdate,
    SupplierCreate,
    SupplierUpdate,
)

MONEY = Decimal("0.01")
TAX_RATE = Decimal("0.05")


def money(value: Decimal) -> Decimal:
    return value.quantize(MONEY, rounding=ROUND_HALF_UP)


def list_suppliers(
    session: Session,
    tenant_id: UUID,
    *,
    search: str | None,
    active: bool | None,
    offset: int,
    limit: int,
) -> tuple[list[Supplier], int]:
    statement = select(Supplier).where(Supplier.tenant_id == tenant_id)
    if search:
        pattern = f"%{search.strip()}%"
        statement = statement.where(
            or_(
                Supplier.name.ilike(pattern),
                Supplier.phone.ilike(pattern),
                Supplier.email.ilike(pattern),
                Supplier.code.ilike(pattern),
            )
        )
    if active is not None:
        statement = statement.where(Supplier.active.is_(active))
    total = session.scalar(select(func.count()).select_from(statement.subquery())) or 0
    items = list(
        session.scalars(statement.order_by(Supplier.name, Supplier.id).offset(offset).limit(limit))
    )
    return items, total


def create_supplier(
    session: Session,
    tenant_id: UUID,
    body: SupplierCreate,
) -> Supplier:
    name_exists = session.scalar(
        select(Supplier.id).where(
            Supplier.tenant_id == tenant_id,
            func.lower(func.trim(Supplier.name)) == body.name.lower(),
        )
    )
    if name_exists is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Supplier name already exists"
        )
    code = f"SUP-{uuid4().hex[:8].upper()}"
    while session.scalar(
        select(Supplier.id).where(Supplier.tenant_id == tenant_id, Supplier.code == code)
    ):
        code = f"SUP-{uuid4().hex[:8].upper()}"
    supplier = Supplier(tenant_id=tenant_id, code=code, **body.model_dump())
    session.add(supplier)
    session.flush()
    return supplier


def get_supplier(session: Session, tenant_id: UUID, supplier_id: UUID) -> Supplier:
    supplier = session.scalar(
        select(Supplier).where(Supplier.id == supplier_id, Supplier.tenant_id == tenant_id)
    )
    if supplier is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Supplier not found")
    return supplier


def update_supplier(
    session: Session,
    tenant_id: UUID,
    supplier_id: UUID,
    changes: SupplierUpdate,
) -> Supplier:
    supplier = get_supplier(session, tenant_id, supplier_id)
    values = changes.model_dump(exclude_unset=True)
    if "name" in values:
        duplicate = session.scalar(
            select(Supplier.id).where(
                Supplier.tenant_id == tenant_id,
                Supplier.id != supplier_id,
                func.lower(func.trim(Supplier.name)) == values["name"].lower(),
            )
        )
        if duplicate is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT, detail="Supplier name already exists"
            )
    for field, value in values.items():
        setattr(supplier, field, value)
    session.flush()
    return supplier


def _ensure_location(session: Session, tenant_id: UUID, location_id: UUID) -> BusinessLocation:
    location = session.scalar(
        select(BusinessLocation).where(
            BusinessLocation.id == location_id,
            BusinessLocation.tenant_id == tenant_id,
            BusinessLocation.active.is_(True),
        )
    )
    if location is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Delivery location not found",
        )
    return location


def _ensure_location_scope(
    location_id: UUID,
    allowed_location_ids: set[UUID] | None,
) -> None:
    if allowed_location_ids is not None and location_id not in allowed_location_ids:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Location access denied")


def _calculate_line(
    session: Session,
    tenant_id: UUID,
    product_id: UUID,
    quantity: Decimal,
    unit_price: Decimal,
    discount_percent: Decimal,
    prices_include_tax: bool,
) -> tuple[Product, Decimal, Decimal, Decimal, Decimal]:
    product = session.scalar(
        select(Product).where(Product.id == product_id, Product.tenant_id == tenant_id)
    )
    if product is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    gross = quantity * unit_price
    discount_amount = gross * discount_percent / Decimal("100")
    taxable = gross - discount_amount
    vat_code = product.vat_code
    if vat_code in {"SR", "RC"}:
        if prices_include_tax:
            tax_amount = taxable - taxable / (Decimal("1") + TAX_RATE)
        else:
            tax_amount = taxable * TAX_RATE
    else:
        tax_amount = Decimal("0")
    tax_amount = money(tax_amount)
    taxable = money(taxable)
    line_total = taxable if prices_include_tax else taxable + tax_amount
    line_total = money(line_total)
    discount_amount = money(discount_amount)
    return product, taxable, discount_amount, tax_amount, line_total


def _generate_po_number(session: Session, tenant_id: UUID) -> str:
    while True:
        number = f"PO-{date.today().strftime('%Y%m%d')}-{uuid4().hex[:6].upper()}"
        exists = session.scalar(
            select(PurchaseOrder.id).where(
                PurchaseOrder.tenant_id == tenant_id,
                func.lower(func.trim(PurchaseOrder.number)) == number.lower(),
            )
        )
        if exists is None:
            return number


def create_purchase_order(
    session: Session,
    tenant_id: UUID,
    created_by: UUID,
    allowed_location_ids: set[UUID] | None,
    body: PurchaseOrderCreate,
) -> PurchaseOrder:
    supplier = get_supplier(session, tenant_id, body.supplier_id)
    if not supplier.active:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Supplier is inactive"
        )
    _ensure_location(session, tenant_id, body.location_id)
    _ensure_location_scope(body.location_id, allowed_location_ids)

    order = PurchaseOrder(
        tenant_id=tenant_id,
        supplier_id=supplier.id,
        location_id=body.location_id,
        number=_generate_po_number(session, tenant_id),
        order_date=body.order_date,
        expected_date=body.expected_date,
        supplier_reference=body.supplier_reference,
        prices_include_tax=body.prices_include_tax,
        status="draft",
        note=body.note,
        created_by=created_by,
        subtotal=Decimal("0"),
        discount_total=Decimal("0"),
        tax_total=Decimal("0"),
        grand_total=Decimal("0"),
    )
    session.add(order)
    session.flush()

    subtotal = Decimal("0")
    discount_total = Decimal("0")
    tax_total = Decimal("0")
    grand_total = Decimal("0")
    for line in body.items:
        product, taxable, discount_amount, tax_amount, line_total = _calculate_line(
            session,
            tenant_id,
            line.product_id,
            line.quantity,
            line.unit_price,
            line.discount_percent,
            body.prices_include_tax,
        )
        unit = session.get(ProductUnit, product.unit_id)
        if unit is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Invalid product unit"
            )
        item = PurchaseOrderItem(
            tenant_id=tenant_id,
            purchase_order_id=order.id,
            product_id=product.id,
            unit_id=product.unit_id,
            product_name=product.name,
            sku=product.sku,
            unit_code=unit.code,
            quantity=line.quantity,
            unit_price=money(line.unit_price),
            discount_percent=line.discount_percent,
            vat_code=product.vat_code,
            tax_amount=tax_amount,
            line_total=line_total,
        )
        session.add(item)
        subtotal += taxable
        discount_total += discount_amount
        tax_total += tax_amount
        grand_total += line_total
    order.subtotal = money(subtotal)
    order.discount_total = money(discount_total)
    order.tax_total = money(tax_total)
    order.grand_total = money(grand_total)
    session.flush()
    return order


def list_purchase_orders(
    session: Session,
    tenant_id: UUID,
    allowed_location_ids: set[UUID] | None,
    *,
    search: str | None,
    status: str | None,
    supplier_id: UUID | None,
    offset: int,
    limit: int,
) -> tuple[list[PurchaseOrder], int]:
    statement = select(PurchaseOrder).options(selectinload(PurchaseOrder.items)).where(
        PurchaseOrder.tenant_id == tenant_id
    )
    if allowed_location_ids is not None:
        statement = statement.where(PurchaseOrder.location_id.in_(allowed_location_ids))
    if status:
        statement = statement.where(PurchaseOrder.status == status)
    if supplier_id:
        statement = statement.where(PurchaseOrder.supplier_id == supplier_id)
    if search:
        pattern = f"%{search.strip()}%"
        statement = statement.join(Supplier, Supplier.id == PurchaseOrder.supplier_id).where(
            or_(PurchaseOrder.number.ilike(pattern), Supplier.name.ilike(pattern))
        )
    total = session.scalar(select(func.count()).select_from(statement.subquery())) or 0
    items = list(
        session.scalars(
            statement.order_by(PurchaseOrder.order_date.desc(), PurchaseOrder.number)
            .offset(offset)
            .limit(limit)
        )
    )
    return items, total


def get_purchase_order(
    session: Session,
    tenant_id: UUID,
    purchase_order_id: UUID,
    allowed_location_ids: set[UUID] | None,
) -> PurchaseOrder:
    order = session.scalar(
        select(PurchaseOrder).options(selectinload(PurchaseOrder.items)).where(
            PurchaseOrder.id == purchase_order_id,
            PurchaseOrder.tenant_id == tenant_id,
        )
    )
    if order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Purchase order not found"
        )
    _ensure_location_scope(order.location_id, allowed_location_ids)
    return order


def update_purchase_order(
    session: Session,
    tenant_id: UUID,
    purchase_order_id: UUID,
    updated_by: UUID,
    allowed_location_ids: set[UUID] | None,
    changes: PurchaseOrderUpdate,
) -> PurchaseOrder:
    order = get_purchase_order(
        session,
        tenant_id,
        purchase_order_id,
        allowed_location_ids,
    )
    if order.status != "draft":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only draft purchase orders can be edited",
        )
    values = changes.model_dump(exclude_unset=True)
    items = values.pop("items", None)
    if items is not None:
        items = [
            item
            if isinstance(item, PurchaseOrderItemCreate)
            else PurchaseOrderItemCreate.model_validate(item)
            for item in items
        ]
    if items is not None and not items:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Purchase order must contain at least one line",
        )
    if "supplier_id" in values:
        supplier = get_supplier(session, tenant_id, values["supplier_id"])
        if not supplier.active:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Supplier is inactive"
            )
    if "location_id" in values:
        _ensure_location(session, tenant_id, values["location_id"])
        _ensure_location_scope(values["location_id"], allowed_location_ids)
    for field, value in values.items():
        setattr(order, field, value)

    if items is not None:
        order.items.clear()
        subtotal = Decimal("0")
        discount_total = Decimal("0")
        tax_total = Decimal("0")
        grand_total = Decimal("0")
        for line in items:
            product, taxable, discount_amount, tax_amount, line_total = _calculate_line(
                session,
                tenant_id,
                line.product_id,
                line.quantity,
                line.unit_price,
                line.discount_percent,
                values.get("prices_include_tax", order.prices_include_tax),
            )
            unit = session.get(ProductUnit, product.unit_id)
            if unit is None:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Invalid product unit"
                )
            order.items.append(
                PurchaseOrderItem(
                    tenant_id=tenant_id,
                    purchase_order_id=order.id,
                    product_id=product.id,
                    unit_id=product.unit_id,
                    product_name=product.name,
                    sku=product.sku,
                    unit_code=unit.code,
                    quantity=line.quantity,
                    unit_price=money(line.unit_price),
                    discount_percent=line.discount_percent,
                    vat_code=product.vat_code,
                    tax_amount=tax_amount,
                    line_total=line_total,
                )
            )
            subtotal += taxable
            discount_total += discount_amount
            tax_total += tax_amount
            grand_total += line_total
        order.subtotal = money(subtotal)
        order.discount_total = money(discount_total)
        order.tax_total = money(tax_total)
        order.grand_total = money(grand_total)
    order.updated_by = updated_by
    session.flush()
    return order


ALLOWED_TRANSITIONS = {
    "draft": {"waiting_for_approval", "approved", "cancelled"},
    "waiting_for_approval": {"approved", "cancelled"},
    "approved": {"sent", "cancelled", "closed"},
    "sent": {"partly_received", "received", "cancelled", "closed"},
    "partly_received": {"received", "closed", "cancelled"},
    "received": {"closed", "cancelled"},
    "closed": set(),
    "cancelled": set(),
}


def change_purchase_order_status(
    session: Session,
    tenant_id: UUID,
    purchase_order_id: UUID,
    new_status: str,
    allowed_location_ids: set[UUID] | None,
    updated_by: UUID,
) -> PurchaseOrder:
    order = get_purchase_order(session, tenant_id, purchase_order_id, allowed_location_ids)
    if new_status not in ALLOWED_TRANSITIONS.get(order.status, set()):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot change purchase order status from {order.status} to {new_status}",
        )
    order.status = new_status
    order.updated_by = updated_by
    session.flush()
    return order
