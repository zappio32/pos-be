from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from pos_api.db.session import get_db_session
from pos_api.dependencies import (
    Principal,
    require_csrf,
    sales_approve_required,
    sales_cancel_required,
    sales_manage_required,
    sales_read_required,
)
from pos_api.schemas.sales import (
    CustomerCreate,
    CustomerListResponse,
    CustomerResponse,
    CustomerTransactionListResponse,
    CustomerTransactionResponse,
    CustomerUpdate,
    SalesDeliveryCreate,
    SalesDeliveryListResponse,
    SalesDeliveryResponse,
    SalesDeliveryUpdate,
    SalesInvoiceCreate,
    SalesInvoiceListResponse,
    SalesInvoiceResponse,
    SalesInvoiceUpdate,
    SalesOrderCreate,
    SalesOrderListResponse,
    SalesOrderResponse,
    SalesOrderUpdate,
    SalesQuotationCreate,
    SalesQuotationListResponse,
    SalesQuotationResponse,
    SalesQuotationUpdate,
    SalesStatusAction,
)
from pos_api.services.audit import record_audit_event
from pos_api.services.identity import allowed_location_ids
from pos_api.services.sales import (
    cancel_invoice,
    change_delivery_status,
    change_quotation_status,
    change_sales_order_status,
    convert_quotation_to_order,
    create_customer,
    create_delivery,
    create_invoice,
    create_quotation,
    create_sales_order,
    get_customer,
    get_delivery,
    get_invoice,
    get_quotation,
    get_sales_order,
    list_customer_transactions,
    list_customers,
    list_deliveries,
    list_invoices,
    list_quotations,
    list_sales_orders,
    post_invoice,
    update_customer,
    update_delivery,
    update_invoice,
    update_quotation,
    update_sales_order,
)

router = APIRouter(prefix="/api/v1", tags=["sales"])


def _audit(
    session: Session,
    request: Request,
    principal: Principal,
    action: str,
) -> None:
    record_audit_event(
        session,
        request,
        action=action,
        result="success",
        tenant_id=principal.tenant.id,
        actor_user_id=principal.user.id,
        location_id=principal.auth_session.current_location_id,
    )


@router.get("/customers", response_model=CustomerListResponse)
def get_customers(
    search: str | None = None,
    active: bool | None = None,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    principal: Principal = Depends(sales_read_required),
    session: Session = Depends(get_db_session),
) -> CustomerListResponse:
    items, total = list_customers(
        session,
        principal.tenant.id,
        search=search,
        active=active,
        offset=offset,
        limit=limit,
    )
    return CustomerListResponse(
        items=[CustomerResponse.model_validate(row) for row in items],
        total=total,
    )


@router.get("/customers/{customer_id}", response_model=CustomerResponse)
def get_customer_detail(
    customer_id: UUID,
    principal: Principal = Depends(sales_read_required),
    session: Session = Depends(get_db_session),
) -> CustomerResponse:
    return CustomerResponse.model_validate(get_customer(session, principal.tenant.id, customer_id))


@router.get(
    "/customers/{customer_id}/transactions",
    response_model=CustomerTransactionListResponse,
)
def get_customer_transactions(
    customer_id: UUID,
    principal: Principal = Depends(sales_read_required),
    session: Session = Depends(get_db_session),
) -> CustomerTransactionListResponse:
    allowed_ids = allowed_location_ids(
        session,
        principal.tenant.id,
        principal.user.id,
        principal.membership.role_code,
    )
    items = list_customer_transactions(
        session,
        principal.tenant.id,
        customer_id,
        allowed_ids,
    )
    return CustomerTransactionListResponse(
        items=[CustomerTransactionResponse.model_validate(item) for item in items]
    )


@router.post("/customers", response_model=CustomerResponse, status_code=status.HTTP_201_CREATED)
def post_customer(
    body: CustomerCreate,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(sales_manage_required),
    session: Session = Depends(get_db_session),
) -> CustomerResponse:
    customer = create_customer(session, principal.tenant.id, body)
    _audit(session, request, principal, "customer.create")
    session.commit()
    session.refresh(customer)
    return CustomerResponse.model_validate(customer)


@router.patch("/customers/{customer_id}", response_model=CustomerResponse)
def patch_customer(
    customer_id: UUID,
    body: CustomerUpdate,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(sales_manage_required),
    session: Session = Depends(get_db_session),
) -> CustomerResponse:
    customer = update_customer(session, principal.tenant.id, customer_id, body)
    _audit(session, request, principal, "customer.update")
    session.commit()
    session.refresh(customer)
    return CustomerResponse.model_validate(customer)


@router.get("/sales-quotations", response_model=SalesQuotationListResponse)
def get_quotations(
    search: str | None = None,
    status: str | None = None,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    principal: Principal = Depends(sales_read_required),
    session: Session = Depends(get_db_session),
) -> SalesQuotationListResponse:
    allowed_ids = allowed_location_ids(
        session,
        principal.tenant.id,
        principal.user.id,
        principal.membership.role_code,
    )
    items, total = list_quotations(
        session,
        principal.tenant.id,
        allowed_ids,
        search=search,
        status=status,
        offset=offset,
        limit=limit,
    )
    return SalesQuotationListResponse(
        items=[SalesQuotationResponse.model_validate(row) for row in items],
        total=total,
    )


@router.get("/sales-quotations/{quotation_id}", response_model=SalesQuotationResponse)
def get_quotation_detail(
    quotation_id: UUID,
    principal: Principal = Depends(sales_read_required),
    session: Session = Depends(get_db_session),
) -> SalesQuotationResponse:
    allowed_ids = allowed_location_ids(
        session,
        principal.tenant.id,
        principal.user.id,
        principal.membership.role_code,
    )
    quotation = get_quotation(session, principal.tenant.id, quotation_id, allowed_ids)
    return SalesQuotationResponse.model_validate(quotation)


@router.post(
    "/sales-quotations",
    response_model=SalesQuotationResponse,
    status_code=status.HTTP_201_CREATED,
)
def post_quotation(
    body: SalesQuotationCreate,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(sales_manage_required),
    session: Session = Depends(get_db_session),
) -> SalesQuotationResponse:
    allowed_ids = allowed_location_ids(
        session,
        principal.tenant.id,
        principal.user.id,
        principal.membership.role_code,
    )
    quotation = create_quotation(
        session,
        principal.tenant.id,
        principal.user.id,
        allowed_ids,
        body,
    )
    _audit(session, request, principal, "sales_quotation.create")
    session.commit()
    session.refresh(quotation)
    return SalesQuotationResponse.model_validate(quotation)


@router.patch("/sales-quotations/{quotation_id}", response_model=SalesQuotationResponse)
def patch_quotation(
    quotation_id: UUID,
    body: SalesQuotationUpdate,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(sales_manage_required),
    session: Session = Depends(get_db_session),
) -> SalesQuotationResponse:
    allowed_ids = allowed_location_ids(
        session,
        principal.tenant.id,
        principal.user.id,
        principal.membership.role_code,
    )
    quotation = update_quotation(
        session,
        principal.tenant.id,
        quotation_id,
        allowed_ids,
        body,
    )
    _audit(session, request, principal, "sales_quotation.update")
    session.commit()
    session.refresh(quotation)
    return SalesQuotationResponse.model_validate(quotation)


@router.post("/sales-quotations/{quotation_id}/status", response_model=SalesQuotationResponse)
def quotation_status(
    quotation_id: UUID,
    body: SalesStatusAction,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(sales_approve_required),
    session: Session = Depends(get_db_session),
) -> SalesQuotationResponse:
    allowed_ids = allowed_location_ids(
        session,
        principal.tenant.id,
        principal.user.id,
        principal.membership.role_code,
    )
    quotation = change_quotation_status(
        session,
        principal.tenant.id,
        quotation_id,
        body.status,
        allowed_ids,
        principal.user.id,
    )
    _audit(session, request, principal, "sales_quotation.status_change")
    session.commit()
    session.refresh(quotation)
    return SalesQuotationResponse.model_validate(quotation)


@router.post("/sales-quotations/{quotation_id}/convert-to-order", response_model=dict)
def convert_quotation(
    quotation_id: UUID,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(sales_manage_required),
    session: Session = Depends(get_db_session),
) -> dict:
    allowed_ids = allowed_location_ids(
        session,
        principal.tenant.id,
        principal.user.id,
        principal.membership.role_code,
    )
    order = convert_quotation_to_order(
        session,
        principal.tenant.id,
        quotation_id,
        allowed_ids,
        principal.user.id,
    )
    _audit(session, request, principal, "sales_quotation.converted")
    session.commit()
    session.refresh(order)
    return {"order_id": str(order.id), "number": order.number}


@router.get("/sales-orders", response_model=SalesOrderListResponse)
def get_sales_orders(
    search: str | None = None,
    status: str | None = None,
    customer_id: UUID | None = None,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    principal: Principal = Depends(sales_read_required),
    session: Session = Depends(get_db_session),
) -> SalesOrderListResponse:
    allowed_ids = allowed_location_ids(
        session,
        principal.tenant.id,
        principal.user.id,
        principal.membership.role_code,
    )
    items, total = list_sales_orders(
        session,
        principal.tenant.id,
        allowed_ids,
        search=search,
        status=status,
        customer_id=customer_id,
        offset=offset,
        limit=limit,
    )
    return SalesOrderListResponse(
        items=[SalesOrderResponse.model_validate(row) for row in items],
        total=total,
    )


@router.get("/sales-orders/{order_id}", response_model=SalesOrderResponse)
def get_sales_order_detail(
    order_id: UUID,
    principal: Principal = Depends(sales_read_required),
    session: Session = Depends(get_db_session),
) -> SalesOrderResponse:
    allowed_ids = allowed_location_ids(
        session,
        principal.tenant.id,
        principal.user.id,
        principal.membership.role_code,
    )
    order = get_sales_order(session, principal.tenant.id, order_id, allowed_ids)
    return SalesOrderResponse.model_validate(order)


@router.post(
    "/sales-orders",
    response_model=SalesOrderResponse,
    status_code=status.HTTP_201_CREATED,
)
def post_sales_order(
    body: SalesOrderCreate,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(sales_manage_required),
    session: Session = Depends(get_db_session),
) -> SalesOrderResponse:
    allowed_ids = allowed_location_ids(
        session,
        principal.tenant.id,
        principal.user.id,
        principal.membership.role_code,
    )
    order = create_sales_order(
        session,
        principal.tenant.id,
        principal.user.id,
        allowed_ids,
        body,
    )
    _audit(session, request, principal, "sales_order.create")
    session.commit()
    session.refresh(order)
    return SalesOrderResponse.model_validate(order)


@router.patch("/sales-orders/{order_id}", response_model=SalesOrderResponse)
def patch_sales_order(
    order_id: UUID,
    body: SalesOrderUpdate,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(sales_manage_required),
    session: Session = Depends(get_db_session),
) -> SalesOrderResponse:
    allowed_ids = allowed_location_ids(
        session,
        principal.tenant.id,
        principal.user.id,
        principal.membership.role_code,
    )
    order = update_sales_order(
        session,
        principal.tenant.id,
        order_id,
        principal.user.id,
        allowed_ids,
        body,
    )
    _audit(session, request, principal, "sales_order.update")
    session.commit()
    session.refresh(order)
    return SalesOrderResponse.model_validate(order)


@router.post("/sales-orders/{order_id}/status", response_model=SalesOrderResponse)
def sales_order_status(
    order_id: UUID,
    body: SalesStatusAction,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(sales_approve_required),
    session: Session = Depends(get_db_session),
) -> SalesOrderResponse:
    allowed_ids = allowed_location_ids(
        session,
        principal.tenant.id,
        principal.user.id,
        principal.membership.role_code,
    )
    order = change_sales_order_status(
        session,
        principal.tenant.id,
        order_id,
        body.status,
        allowed_ids,
        principal.user.id,
    )
    _audit(session, request, principal, "sales_order.status_change")
    session.commit()
    session.refresh(order)
    return SalesOrderResponse.model_validate(order)


@router.post("/sales-orders/{order_id}/cancel", response_model=SalesOrderResponse)
def cancel_sales_order(
    order_id: UUID,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(sales_cancel_required),
    session: Session = Depends(get_db_session),
) -> SalesOrderResponse:
    allowed_ids = allowed_location_ids(
        session,
        principal.tenant.id,
        principal.user.id,
        principal.membership.role_code,
    )
    order = change_sales_order_status(
        session,
        principal.tenant.id,
        order_id,
        "cancelled",
        allowed_ids,
        principal.user.id,
    )
    _audit(session, request, principal, "sales_order.cancel")
    session.commit()
    session.refresh(order)
    return SalesOrderResponse.model_validate(order)


@router.get("/sales-deliveries", response_model=SalesDeliveryListResponse)
def get_deliveries(
    search: str | None = None,
    status: str | None = None,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    principal: Principal = Depends(sales_read_required),
    session: Session = Depends(get_db_session),
) -> SalesDeliveryListResponse:
    allowed_ids = allowed_location_ids(
        session,
        principal.tenant.id,
        principal.user.id,
        principal.membership.role_code,
    )
    items, total = list_deliveries(
        session,
        principal.tenant.id,
        allowed_ids,
        search=search,
        status=status,
        offset=offset,
        limit=limit,
    )
    return SalesDeliveryListResponse(
        items=[SalesDeliveryResponse.model_validate(row) for row in items],
        total=total,
    )


@router.get("/sales-deliveries/{delivery_id}", response_model=SalesDeliveryResponse)
def get_delivery_detail(
    delivery_id: UUID,
    principal: Principal = Depends(sales_read_required),
    session: Session = Depends(get_db_session),
) -> SalesDeliveryResponse:
    allowed_ids = allowed_location_ids(
        session,
        principal.tenant.id,
        principal.user.id,
        principal.membership.role_code,
    )
    delivery = get_delivery(session, principal.tenant.id, delivery_id, allowed_ids)
    return SalesDeliveryResponse.model_validate(delivery)


@router.post(
    "/sales-deliveries",
    response_model=SalesDeliveryResponse,
    status_code=status.HTTP_201_CREATED,
)
def post_delivery(
    body: SalesDeliveryCreate,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(sales_manage_required),
    session: Session = Depends(get_db_session),
) -> SalesDeliveryResponse:
    allowed_ids = allowed_location_ids(
        session,
        principal.tenant.id,
        principal.user.id,
        principal.membership.role_code,
    )
    delivery = create_delivery(
        session,
        principal.tenant.id,
        principal.user.id,
        allowed_ids,
        body,
    )
    _audit(session, request, principal, "sales_delivery.create")
    session.commit()
    session.refresh(delivery)
    return SalesDeliveryResponse.model_validate(delivery)


@router.patch("/sales-deliveries/{delivery_id}", response_model=SalesDeliveryResponse)
def patch_delivery(
    delivery_id: UUID,
    body: SalesDeliveryUpdate,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(sales_manage_required),
    session: Session = Depends(get_db_session),
) -> SalesDeliveryResponse:
    allowed_ids = allowed_location_ids(
        session,
        principal.tenant.id,
        principal.user.id,
        principal.membership.role_code,
    )
    delivery = update_delivery(
        session,
        principal.tenant.id,
        delivery_id,
        allowed_ids,
        principal.user.id,
        body,
    )
    _audit(session, request, principal, "sales_delivery.update")
    session.commit()
    session.refresh(delivery)
    return SalesDeliveryResponse.model_validate(delivery)


@router.post("/sales-deliveries/{delivery_id}/status", response_model=SalesDeliveryResponse)
def delivery_status(
    delivery_id: UUID,
    body: SalesStatusAction,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(sales_approve_required),
    session: Session = Depends(get_db_session),
) -> SalesDeliveryResponse:
    allowed_ids = allowed_location_ids(
        session,
        principal.tenant.id,
        principal.user.id,
        principal.membership.role_code,
    )
    delivery = change_delivery_status(
        session,
        principal.tenant.id,
        delivery_id,
        body.status,
        allowed_ids,
        principal.user.id,
    )
    _audit(session, request, principal, "sales_delivery.status_change")
    session.commit()
    session.refresh(delivery)
    return SalesDeliveryResponse.model_validate(delivery)


@router.get("/sales-invoices", response_model=SalesInvoiceListResponse)
def get_invoices(
    search: str | None = None,
    status: str | None = None,
    invoice_type: str | None = None,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    principal: Principal = Depends(sales_read_required),
    session: Session = Depends(get_db_session),
) -> SalesInvoiceListResponse:
    allowed_ids = allowed_location_ids(
        session,
        principal.tenant.id,
        principal.user.id,
        principal.membership.role_code,
    )
    items, total = list_invoices(
        session,
        principal.tenant.id,
        allowed_ids,
        search=search,
        status=status,
        invoice_type=invoice_type,
        offset=offset,
        limit=limit,
    )
    return SalesInvoiceListResponse(
        items=[SalesInvoiceResponse.model_validate(row) for row in items],
        total=total,
    )


@router.get("/sales-invoices/{invoice_id}", response_model=SalesInvoiceResponse)
def get_invoice_detail(
    invoice_id: UUID,
    principal: Principal = Depends(sales_read_required),
    session: Session = Depends(get_db_session),
) -> SalesInvoiceResponse:
    allowed_ids = allowed_location_ids(
        session,
        principal.tenant.id,
        principal.user.id,
        principal.membership.role_code,
    )
    invoice = get_invoice(session, principal.tenant.id, invoice_id, allowed_ids)
    return SalesInvoiceResponse.model_validate(invoice)


@router.post(
    "/sales-invoices",
    response_model=SalesInvoiceResponse,
    status_code=status.HTTP_201_CREATED,
)
def post_invoice_create(
    body: SalesInvoiceCreate,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(sales_manage_required),
    session: Session = Depends(get_db_session),
) -> SalesInvoiceResponse:
    allowed_ids = allowed_location_ids(
        session,
        principal.tenant.id,
        principal.user.id,
        principal.membership.role_code,
    )
    invoice = create_invoice(
        session,
        principal.tenant.id,
        principal.user.id,
        allowed_ids,
        body,
    )
    _audit(session, request, principal, "sales_invoice.create")
    session.commit()
    session.refresh(invoice)
    return SalesInvoiceResponse.model_validate(invoice)


@router.patch("/sales-invoices/{invoice_id}", response_model=SalesInvoiceResponse)
def patch_invoice(
    invoice_id: UUID,
    body: SalesInvoiceUpdate,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(sales_manage_required),
    session: Session = Depends(get_db_session),
) -> SalesInvoiceResponse:
    allowed_ids = allowed_location_ids(
        session,
        principal.tenant.id,
        principal.user.id,
        principal.membership.role_code,
    )
    invoice = update_invoice(
        session,
        principal.tenant.id,
        invoice_id,
        allowed_ids,
        principal.user.id,
        body,
    )
    _audit(session, request, principal, "sales_invoice.update")
    session.commit()
    session.refresh(invoice)
    return SalesInvoiceResponse.model_validate(invoice)


@router.post("/sales-invoices/{invoice_id}/post", response_model=SalesInvoiceResponse)
def post_invoice_action(
    invoice_id: UUID,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(sales_approve_required),
    session: Session = Depends(get_db_session),
) -> SalesInvoiceResponse:
    allowed_ids = allowed_location_ids(
        session,
        principal.tenant.id,
        principal.user.id,
        principal.membership.role_code,
    )
    invoice = post_invoice(
        session,
        principal.tenant.id,
        invoice_id,
        allowed_ids,
        principal.user.id,
    )
    _audit(session, request, principal, "sales_invoice.post")
    session.commit()
    session.refresh(invoice)
    return SalesInvoiceResponse.model_validate(invoice)


@router.post("/sales-invoices/{invoice_id}/cancel", response_model=SalesInvoiceResponse)
def cancel_invoice_action(
    invoice_id: UUID,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(sales_cancel_required),
    session: Session = Depends(get_db_session),
) -> SalesInvoiceResponse:
    allowed_ids = allowed_location_ids(
        session,
        principal.tenant.id,
        principal.user.id,
        principal.membership.role_code,
    )
    invoice = cancel_invoice(
        session,
        principal.tenant.id,
        invoice_id,
        allowed_ids,
        principal.user.id,
    )
    _audit(session, request, principal, "sales_invoice.cancel")
    session.commit()
    session.refresh(invoice)
    return SalesInvoiceResponse.model_validate(invoice)
