from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from pos_api.db.models import (
    BusinessLocation,
    Customer,
    Product,
    ProductUnit,
    SalesOrder,
    SalesOrderLine,
    SalesQuotation,
    SalesQuotationLine,
)
from pos_api.schemas.sales import (
    CustomerCreate,
    CustomerUpdate,
    SalesLineCreate,
    SalesOrderCreate,
    SalesOrderUpdate,
    SalesQuotationCreate,
    SalesQuotationUpdate,
)

MONEY = Decimal("0.01")
TAX_RATE = Decimal("0.05")


def money(value: Decimal) -> Decimal:
    return value.quantize(MONEY, rounding=ROUND_HALF_UP)


def list_customers(
    session: Session,
    tenant_id: UUID,
    *,
    search: str | None,
    active: bool | None,
    offset: int,
    limit: int,
) -> tuple[list[Customer], int]:
    statement = select(Customer).where(Customer.tenant_id == tenant_id)
    if search:
        pattern = f"%{search.strip()}%"
        statement = statement.where(
            or_(
                Customer.name.ilike(pattern),
                Customer.phone.ilike(pattern),
                Customer.email.ilike(pattern),
                Customer.code.ilike(pattern),
            )
        )
    if active is not None:
        statement = statement.where(Customer.active.is_(active))
    total = session.scalar(select(func.count()).select_from(statement.subquery())) or 0
    items = list(
        session.scalars(statement.order_by(Customer.name, Customer.id).offset(offset).limit(limit))
    )
    return items, total


def _customer_identity_exists(
    session: Session,
    tenant_id: UUID,
    *,
    name: str,
    phone: str | None,
    email: str | None,
    exclude_id: UUID | None = None,
) -> bool:
    statement = select(Customer.id).where(
        Customer.tenant_id == tenant_id,
        or_(
            func.lower(func.trim(Customer.name)) == name.lower().strip(),
            phone is not None and func.lower(func.trim(Customer.phone)) == phone.lower().strip(),
            email is not None and func.lower(func.trim(Customer.email)) == email.lower().strip(),
        ),
    )
    if exclude_id is not None:
        statement = statement.where(Customer.id != exclude_id)
    return session.scalar(statement.limit(1)) is not None


def create_customer(
    session: Session,
    tenant_id: UUID,
    body: CustomerCreate,
) -> Customer:
    if _customer_identity_exists(
        session,
        tenant_id,
        name=body.name,
        phone=body.phone,
        email=str(body.email) if body.email is not None else None,
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Customer name, phone or email already exists",
        )
    code = f"CUS-{uuid4().hex[:8].upper()}"
    while session.scalar(
        select(Customer.id).where(Customer.tenant_id == tenant_id, Customer.code == code)
    ):
        code = f"CUS-{uuid4().hex[:8].upper()}"
    values = body.model_dump(mode="json")
    values["email"] = str(body.email) if body.email is not None else None
    customer = Customer(tenant_id=tenant_id, code=code, **values)
    session.add(customer)
    session.flush()
    return customer


def get_customer(session: Session, tenant_id: UUID, customer_id: UUID) -> Customer:
    customer = session.scalar(
        select(Customer).where(
            Customer.id == customer_id,
            Customer.tenant_id == tenant_id,
        )
    )
    if customer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found")
    return customer


def update_customer(
    session: Session,
    tenant_id: UUID,
    customer_id: UUID,
    changes: CustomerUpdate,
) -> Customer:
    customer = get_customer(session, tenant_id, customer_id)
    values = changes.model_dump(exclude_unset=True)
    name = values.get("name", customer.name)
    phone = values.get("phone", customer.phone)
    email = values.get("email", customer.email)
    email_value = str(email) if email is not None else None
    if _customer_identity_exists(
        session,
        tenant_id,
        name=name,
        phone=phone,
        email=email_value,
        exclude_id=customer_id,
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Customer name, phone or email already exists",
        )
    for field, value in values.items():
        setattr(customer, field, str(value) if field == "email" and value is not None else value)
    session.flush()
    return customer


def _ensure_location(
    session: Session,
    tenant_id: UUID,
    location_id: UUID,
) -> BusinessLocation:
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
            detail="Selling location not found",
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
    line: SalesLineCreate,
    prices_include_tax: bool,
) -> tuple[Product, Decimal, Decimal, Decimal, Decimal]:
    product = session.scalar(
        select(Product).where(Product.id == line.product_id, Product.tenant_id == tenant_id)
    )
    if product is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    gross = line.quantity * line.unit_price
    discount_amount = gross * line.discount_percent / Decimal("100")
    taxable = money(gross - discount_amount)
    vat_code = product.vat_code
    if vat_code in {"SR", "RC"}:
        if prices_include_tax:
            tax_amount = taxable - taxable / (Decimal("1") + TAX_RATE)
        else:
            tax_amount = taxable * TAX_RATE
    else:
        tax_amount = Decimal("0")
    tax_amount = money(tax_amount)
    line_total = money(taxable if prices_include_tax else taxable + tax_amount)
    discount_amount = money(discount_amount)
    return product, taxable, discount_amount, tax_amount, line_total


def _generate_document_number(
    session: Session,
    tenant_id: UUID,
    prefix: str,
    model,
) -> str:
    while True:
        number = f"{prefix}-{date.today().strftime('%Y%m%d')}-{uuid4().hex[:6].upper()}"
        exists = session.scalar(
            select(model.id).where(
                model.tenant_id == tenant_id,
                func.lower(func.trim(model.number)) == number.lower(),
            )
        )
        if exists is None:
            return number


def list_quotations(
    session: Session,
    tenant_id: UUID,
    allowed_location_ids: set[UUID] | None,
    *,
    search: str | None,
    status: str | None,
    offset: int,
    limit: int,
) -> tuple[list[SalesQuotation], int]:
    statement = (
        select(SalesQuotation)
        .options(selectinload(SalesQuotation.lines))
        .where(SalesQuotation.tenant_id == tenant_id)
    )
    if allowed_location_ids is not None:
        statement = statement.where(SalesQuotation.location_id.in_(allowed_location_ids))
    if status:
        statement = statement.where(SalesQuotation.status == status)
    if search:
        pattern = f"%{search.strip()}%"
        statement = statement.join(Customer, Customer.id == SalesQuotation.customer_id).where(
            or_(SalesQuotation.number.ilike(pattern), Customer.name.ilike(pattern))
        )
    total = session.scalar(select(func.count()).select_from(statement.subquery())) or 0
    items = list(
        session.scalars(
            statement.order_by(SalesQuotation.quotation_date.desc(), SalesQuotation.number)
            .offset(offset)
            .limit(limit)
        )
    )
    return items, total


def get_quotation(
    session: Session,
    tenant_id: UUID,
    quotation_id: UUID,
    allowed_location_ids: set[UUID] | None,
) -> SalesQuotation:
    quotation = session.scalar(
        select(SalesQuotation)
        .options(selectinload(SalesQuotation.lines))
        .where(
            SalesQuotation.id == quotation_id,
            SalesQuotation.tenant_id == tenant_id,
        )
    )
    if quotation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quotation not found")
    _ensure_location_scope(quotation.location_id, allowed_location_ids)
    return quotation


def create_quotation(
    session: Session,
    tenant_id: UUID,
    created_by: UUID,
    allowed_location_ids: set[UUID] | None,
    body: SalesQuotationCreate,
) -> SalesQuotation:
    customer = get_customer(session, tenant_id, body.customer_id)
    if not customer.active:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Customer is inactive"
        )
    _ensure_location(session, tenant_id, body.location_id)
    _ensure_location_scope(body.location_id, allowed_location_ids)
    quotation = SalesQuotation(
        tenant_id=tenant_id,
        customer_id=customer.id,
        location_id=body.location_id,
        number=_generate_document_number(session, tenant_id, "QT", SalesQuotation),
        quotation_date=body.quotation_date,
        valid_until=body.valid_until,
        sales_channel=body.sales_channel,
        customer_reference=body.customer_reference,
        acquisition_source=body.acquisition_source,
        campaign_code=body.campaign_code,
        prices_include_tax=body.prices_include_tax,
        status="draft",
        note=body.note,
        subtotal=Decimal("0"),
        discount_total=Decimal("0"),
        tax_total=Decimal("0"),
        grand_total=Decimal("0"),
        created_by=created_by,
    )
    session.add(quotation)
    session.flush()
    _populate_sales_lines(
        session,
        tenant_id,
        quotation,
        body.items,
        body.prices_include_tax,
        quotation_type="quotation",
    )
    session.flush()
    return quotation


def _populate_sales_lines(
    session: Session,
    tenant_id: UUID,
    document,
    items: list[SalesLineCreate],
    prices_include_tax: bool,
    *,
    quotation_type: str,
) -> None:
    document.lines.clear()
    subtotal = Decimal("0")
    discount_total = Decimal("0")
    tax_total = Decimal("0")
    grand_total = Decimal("0")
    for line in items:
        product, taxable, discount_amount, tax_amount, line_total = _calculate_line(
            session,
            tenant_id,
            line,
            prices_include_tax,
        )
        unit = session.get(ProductUnit, product.unit_id)
        if unit is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Invalid product unit",
            )
        if quotation_type == "quotation":
            document.lines.append(
                SalesQuotationLine(
                    tenant_id=tenant_id,
                    quotation_id=document.id,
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
        else:
            document.lines.append(
                SalesOrderLine(
                    tenant_id=tenant_id,
                    order_id=document.id,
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
    document.subtotal = money(subtotal)
    document.discount_total = money(discount_total)
    document.tax_total = money(tax_total)
    document.grand_total = money(grand_total)


def update_quotation(
    session: Session,
    tenant_id: UUID,
    quotation_id: UUID,
    allowed_location_ids: set[UUID] | None,
    changes: SalesQuotationUpdate,
) -> SalesQuotation:
    quotation = get_quotation(session, tenant_id, quotation_id, allowed_location_ids)
    if quotation.status != "draft":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only draft quotations can be edited",
        )
    values = changes.model_dump(exclude_unset=True)
    items = values.pop("items", None)
    if items is not None:
        items = [
            item if isinstance(item, SalesLineCreate) else SalesLineCreate.model_validate(item)
            for item in items
        ]
    if "customer_id" in values:
        customer = get_customer(session, tenant_id, values["customer_id"])
        if not customer.active:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Customer is inactive"
            )
    if "location_id" in values:
        _ensure_location(session, tenant_id, values["location_id"])
        _ensure_location_scope(values["location_id"], allowed_location_ids)
    for field, value in values.items():
        setattr(quotation, field, value)
    if items is not None:
        _populate_sales_lines(
            session,
            tenant_id,
            quotation,
            items,
            values.get("prices_include_tax", quotation.prices_include_tax),
            quotation_type="quotation",
        )
    session.flush()
    return quotation


QUOTATION_TRANSITIONS = {
    "draft": {"sent", "cancelled"},
    "sent": {"accepted", "declined", "cancelled"},
    "accepted": {"cancelled"},
    "declined": {"cancelled"},
    "turned_into_order": set(),
    "cancelled": set(),
}


def change_quotation_status(
    session: Session,
    tenant_id: UUID,
    quotation_id: UUID,
    new_status: str,
    allowed_location_ids: set[UUID] | None,
    updated_by: UUID,
) -> SalesQuotation:
    quotation = get_quotation(session, tenant_id, quotation_id, allowed_location_ids)
    if new_status not in QUOTATION_TRANSITIONS.get(quotation.status, set()):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot change quotation status from {quotation.status} to {new_status}",
        )
    quotation.status = new_status
    quotation.updated_by = updated_by
    session.flush()
    return quotation


def convert_quotation_to_order(
    session: Session,
    tenant_id: UUID,
    quotation_id: UUID,
    allowed_location_ids: set[UUID] | None,
    created_by: UUID,
) -> SalesOrder:
    quotation = get_quotation(session, tenant_id, quotation_id, allowed_location_ids)
    if quotation.status != "accepted":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only accepted quotations can be converted",
        )
    if quotation.converted_order_id is not None:
        existing = session.get(SalesOrder, quotation.converted_order_id)
        if existing is not None:
            return existing
    order = SalesOrder(
        tenant_id=tenant_id,
        customer_id=quotation.customer_id,
        location_id=quotation.location_id,
        number=_generate_document_number(session, tenant_id, "SO", SalesOrder),
        order_date=date.today(),
        delivery_wanted_by=None,
        customer_reference=quotation.customer_reference,
        sales_channel=quotation.sales_channel,
        acquisition_source=quotation.acquisition_source,
        campaign_code=quotation.campaign_code,
        prices_include_tax=quotation.prices_include_tax,
        status="draft",
        note=quotation.note,
        subtotal=quotation.subtotal,
        discount_total=quotation.discount_total,
        tax_total=quotation.tax_total,
        grand_total=quotation.grand_total,
        source_quotation_id=quotation.id,
        created_by=created_by,
    )
    session.add(order)
    session.flush()
    for line in quotation.lines:
        session.add(
            SalesOrderLine(
                tenant_id=tenant_id,
                order_id=order.id,
                product_id=line.product_id,
                unit_id=line.unit_id,
                product_name=line.product_name,
                sku=line.sku,
                unit_code=line.unit_code,
                quantity=line.quantity,
                unit_price=line.unit_price,
                discount_percent=line.discount_percent,
                vat_code=line.vat_code,
                tax_amount=line.tax_amount,
                line_total=line.line_total,
            )
        )
    quotation.converted_order_id = order.id
    session.flush()
    return order


def list_sales_orders(
    session: Session,
    tenant_id: UUID,
    allowed_location_ids: set[UUID] | None,
    *,
    search: str | None,
    status: str | None,
    customer_id: UUID | None,
    offset: int,
    limit: int,
) -> tuple[list[SalesOrder], int]:
    statement = (
        select(SalesOrder)
        .options(selectinload(SalesOrder.lines))
        .where(SalesOrder.tenant_id == tenant_id)
    )
    if allowed_location_ids is not None:
        statement = statement.where(SalesOrder.location_id.in_(allowed_location_ids))
    if status:
        statement = statement.where(SalesOrder.status == status)
    if customer_id:
        statement = statement.where(SalesOrder.customer_id == customer_id)
    if search:
        pattern = f"%{search.strip()}%"
        statement = statement.join(Customer, Customer.id == SalesOrder.customer_id).where(
            or_(SalesOrder.number.ilike(pattern), Customer.name.ilike(pattern))
        )
    total = session.scalar(select(func.count()).select_from(statement.subquery())) or 0
    items = list(
        session.scalars(
            statement.order_by(SalesOrder.order_date.desc(), SalesOrder.number)
            .offset(offset)
            .limit(limit)
        )
    )
    return items, total


def get_sales_order(
    session: Session,
    tenant_id: UUID,
    order_id: UUID,
    allowed_location_ids: set[UUID] | None,
) -> SalesOrder:
    order = session.scalar(
        select(SalesOrder)
        .options(selectinload(SalesOrder.lines))
        .where(
            SalesOrder.id == order_id,
            SalesOrder.tenant_id == tenant_id,
        )
    )
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sales order not found")
    _ensure_location_scope(order.location_id, allowed_location_ids)
    return order


def create_sales_order(
    session: Session,
    tenant_id: UUID,
    created_by: UUID,
    allowed_location_ids: set[UUID] | None,
    body: SalesOrderCreate,
) -> SalesOrder:
    customer = get_customer(session, tenant_id, body.customer_id)
    if not customer.active:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Customer is inactive"
        )
    _ensure_location(session, tenant_id, body.location_id)
    _ensure_location_scope(body.location_id, allowed_location_ids)
    order = SalesOrder(
        tenant_id=tenant_id,
        customer_id=customer.id,
        location_id=body.location_id,
        number=_generate_document_number(session, tenant_id, "SO", SalesOrder),
        order_date=body.order_date,
        delivery_wanted_by=body.delivery_wanted_by,
        customer_reference=body.customer_reference,
        sales_channel=body.sales_channel,
        acquisition_source=body.acquisition_source,
        campaign_code=body.campaign_code,
        prices_include_tax=body.prices_include_tax,
        status="draft",
        note=body.note,
        subtotal=Decimal("0"),
        discount_total=Decimal("0"),
        tax_total=Decimal("0"),
        grand_total=Decimal("0"),
        created_by=created_by,
    )
    session.add(order)
    session.flush()
    _populate_sales_lines(
        session,
        tenant_id,
        order,
        body.items,
        body.prices_include_tax,
        quotation_type="order",
    )
    session.flush()
    return order


def update_sales_order(
    session: Session,
    tenant_id: UUID,
    order_id: UUID,
    updated_by: UUID,
    allowed_location_ids: set[UUID] | None,
    changes: SalesOrderUpdate,
) -> SalesOrder:
    order = get_sales_order(session, tenant_id, order_id, allowed_location_ids)
    if order.status != "draft":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only draft sales orders can be edited",
        )
    values = changes.model_dump(exclude_unset=True)
    items = values.pop("items", None)
    if items is not None:
        items = [
            item if isinstance(item, SalesLineCreate) else SalesLineCreate.model_validate(item)
            for item in items
        ]
        if not items:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Sales order must contain at least one line",
            )
    if "customer_id" in values:
        customer = get_customer(session, tenant_id, values["customer_id"])
        if not customer.active:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Customer is inactive"
            )
    if "location_id" in values:
        _ensure_location(session, tenant_id, values["location_id"])
        _ensure_location_scope(values["location_id"], allowed_location_ids)
    for field, value in values.items():
        setattr(order, field, value)
    if items is not None:
        _populate_sales_lines(
            session,
            tenant_id,
            order,
            items,
            values.get("prices_include_tax", order.prices_include_tax),
            quotation_type="order",
        )
    order.updated_by = updated_by
    session.flush()
    return order


SALES_ORDER_TRANSITIONS = {
    "draft": {"waiting_for_approval", "confirmed", "cancelled"},
    "waiting_for_approval": {"confirmed", "cancelled"},
    "confirmed": {"partly_delivered", "delivered", "closed", "cancelled"},
    "partly_delivered": {"delivered", "closed", "cancelled"},
    "delivered": {"closed", "cancelled"},
    "closed": set(),
    "cancelled": set(),
}


def change_sales_order_status(
    session: Session,
    tenant_id: UUID,
    order_id: UUID,
    new_status: str,
    allowed_location_ids: set[UUID] | None,
    updated_by: UUID,
) -> SalesOrder:
    order = get_sales_order(session, tenant_id, order_id, allowed_location_ids)
    if new_status not in SALES_ORDER_TRANSITIONS.get(order.status, set()):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot change sales order status from {order.status} to {new_status}",
        )
    order.status = new_status
    order.updated_by = updated_by
    session.flush()
    return order
