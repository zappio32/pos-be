from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from pos_api.db.session import get_db_session
from pos_api.dependencies import (
    Principal,
    purchases_approve_required,
    purchases_cancel_required,
    purchases_create_required,
    purchases_read_required,
    purchases_update_required,
    require_csrf,
    suppliers_manage_required,
    suppliers_read_required,
)
from pos_api.schemas.purchasing import (
    PurchaseOrderCreate,
    PurchaseOrderListResponse,
    PurchaseOrderResponse,
    PurchaseOrderStatusAction,
    PurchaseOrderUpdate,
    SupplierCreate,
    SupplierListResponse,
    SupplierResponse,
    SupplierUpdate,
)
from pos_api.services.audit import record_audit_event
from pos_api.services.identity import allowed_location_ids
from pos_api.services.purchasing import (
    change_purchase_order_status,
    create_purchase_order,
    create_supplier,
    get_purchase_order,
    get_supplier,
    list_purchase_orders,
    list_suppliers,
    update_purchase_order,
    update_supplier,
)

router = APIRouter(prefix="/api/v1", tags=["purchasing"])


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


@router.get("/suppliers", response_model=SupplierListResponse)
def get_suppliers(
    search: str | None = None,
    active: bool | None = None,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    principal: Principal = Depends(suppliers_read_required),
    session: Session = Depends(get_db_session),
) -> SupplierListResponse:
    items, total = list_suppliers(
        session,
        principal.tenant.id,
        search=search,
        active=active,
        offset=offset,
        limit=limit,
    )
    return SupplierListResponse(
        items=[SupplierResponse.model_validate(row) for row in items],
        total=total,
    )


@router.get("/suppliers/{supplier_id}", response_model=SupplierResponse)
def get_supplier_detail(
    supplier_id: UUID,
    principal: Principal = Depends(suppliers_read_required),
    session: Session = Depends(get_db_session),
) -> SupplierResponse:
    return SupplierResponse.model_validate(get_supplier(session, principal.tenant.id, supplier_id))


@router.post("/suppliers", response_model=SupplierResponse, status_code=status.HTTP_201_CREATED)
def post_supplier(
    body: SupplierCreate,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(suppliers_manage_required),
    session: Session = Depends(get_db_session),
) -> SupplierResponse:
    supplier = create_supplier(session, principal.tenant.id, body)
    _audit(session, request, principal, "supplier.create")
    session.commit()
    session.refresh(supplier)
    return SupplierResponse.model_validate(supplier)


@router.patch("/suppliers/{supplier_id}", response_model=SupplierResponse)
def patch_supplier(
    supplier_id: UUID,
    body: SupplierUpdate,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(suppliers_manage_required),
    session: Session = Depends(get_db_session),
) -> SupplierResponse:
    supplier = update_supplier(session, principal.tenant.id, supplier_id, body)
    _audit(session, request, principal, "supplier.update")
    session.commit()
    session.refresh(supplier)
    return SupplierResponse.model_validate(supplier)


@router.get("/purchase-orders", response_model=PurchaseOrderListResponse)
def get_purchase_orders(
    search: str | None = None,
    status_filter: str | None = Query(default=None, alias="status"),
    supplier_id: UUID | None = None,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    principal: Principal = Depends(purchases_read_required),
    session: Session = Depends(get_db_session),
) -> PurchaseOrderListResponse:
    allowed_ids = allowed_location_ids(
        session,
        principal.tenant.id,
        principal.user.id,
        principal.membership.role_code,
    )
    items, total = list_purchase_orders(
        session,
        principal.tenant.id,
        allowed_ids,
        search=search,
        status=status_filter,
        supplier_id=supplier_id,
        offset=offset,
        limit=limit,
    )
    return PurchaseOrderListResponse(
        items=[PurchaseOrderResponse.model_validate(row) for row in items],
        total=total,
    )


@router.get("/purchase-orders/{purchase_order_id}", response_model=PurchaseOrderResponse)
def get_purchase_order_detail(
    purchase_order_id: UUID,
    principal: Principal = Depends(purchases_read_required),
    session: Session = Depends(get_db_session),
) -> PurchaseOrderResponse:
    allowed_ids = allowed_location_ids(
        session,
        principal.tenant.id,
        principal.user.id,
        principal.membership.role_code,
    )
    order = get_purchase_order(
        session,
        principal.tenant.id,
        purchase_order_id,
        allowed_ids,
    )
    return PurchaseOrderResponse.model_validate(order)


@router.post(
    "/purchase-orders",
    response_model=PurchaseOrderResponse,
    status_code=status.HTTP_201_CREATED,
)
def post_purchase_order(
    body: PurchaseOrderCreate,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(purchases_create_required),
    session: Session = Depends(get_db_session),
) -> PurchaseOrderResponse:
    allowed_ids = allowed_location_ids(
        session,
        principal.tenant.id,
        principal.user.id,
        principal.membership.role_code,
    )
    order = create_purchase_order(
        session,
        principal.tenant.id,
        principal.user.id,
        allowed_ids,
        body,
    )
    _audit(session, request, principal, "purchase_order.create")
    session.commit()
    session.refresh(order)
    return PurchaseOrderResponse.model_validate(order)


@router.patch("/purchase-orders/{purchase_order_id}", response_model=PurchaseOrderResponse)
def patch_purchase_order(
    purchase_order_id: UUID,
    body: PurchaseOrderUpdate,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(purchases_update_required),
    session: Session = Depends(get_db_session),
) -> PurchaseOrderResponse:
    allowed_ids = allowed_location_ids(
        session,
        principal.tenant.id,
        principal.user.id,
        principal.membership.role_code,
    )
    order = update_purchase_order(
        session,
        principal.tenant.id,
        purchase_order_id,
        principal.user.id,
        allowed_ids,
        body,
    )
    _audit(session, request, principal, "purchase_order.update")
    session.commit()
    session.refresh(order)
    return PurchaseOrderResponse.model_validate(order)


@router.post("/purchase-orders/{purchase_order_id}/cancel", response_model=PurchaseOrderResponse)
def cancel_purchase_order_endpoint(
    purchase_order_id: UUID,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(purchases_cancel_required),
    session: Session = Depends(get_db_session),
) -> PurchaseOrderResponse:
    allowed_ids = allowed_location_ids(
        session,
        principal.tenant.id,
        principal.user.id,
        principal.membership.role_code,
    )
    order = change_purchase_order_status(
        session,
        principal.tenant.id,
        purchase_order_id,
        "cancelled",
        allowed_ids,
        principal.user.id,
    )
    _audit(session, request, principal, "purchase_order.cancel")
    session.commit()
    session.refresh(order)
    return PurchaseOrderResponse.model_validate(order)


@router.post("/purchase-orders/{purchase_order_id}/status", response_model=PurchaseOrderResponse)
def change_purchase_order_status_endpoint(
    purchase_order_id: UUID,
    body: PurchaseOrderStatusAction,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(purchases_approve_required),
    session: Session = Depends(get_db_session),
) -> PurchaseOrderResponse:
    if body.status == "cancelled":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Use the purchase-order cancel endpoint",
        )
    allowed_ids = allowed_location_ids(
        session,
        principal.tenant.id,
        principal.user.id,
        principal.membership.role_code,
    )
    order = change_purchase_order_status(
        session,
        principal.tenant.id,
        purchase_order_id,
        body.status,
        allowed_ids,
        principal.user.id,
    )
    _audit(session, request, principal, "purchase_order.status_change")
    session.commit()
    session.refresh(order)
    return PurchaseOrderResponse.model_validate(order)
