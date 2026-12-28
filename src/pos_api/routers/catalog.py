from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from pos_api.db.session import get_db_session
from pos_api.dependencies import (
    Principal,
    products_manage_required,
    products_read_required,
    require_csrf,
)
from pos_api.schemas.catalog import (
    BrandCreate,
    BrandResponse,
    BrandUpdate,
    CategoryCreate,
    CategoryResponse,
    CategoryUpdate,
    ProductCreate,
    ProductListResponse,
    ProductResponse,
    ProductUpdate,
    UnitCreate,
    UnitResponse,
    UnitUpdate,
)
from pos_api.services.audit import record_audit_event
from pos_api.services.catalog import (
    create_brand,
    create_category,
    create_product,
    create_unit,
    get_product,
    list_brands,
    list_categories,
    list_products,
    list_units,
    update_brand,
    update_category,
    update_product,
    update_unit,
)

router = APIRouter(prefix="/api/v1", tags=["product catalogue"])


def _audit(session: Session, request: Request, principal: Principal, action: str) -> None:
    record_audit_event(
        session,
        request,
        action=action,
        result="success",
        tenant_id=principal.tenant.id,
        actor_user_id=principal.user.id,
        location_id=principal.auth_session.current_location_id,
    )


@router.get("/product-categories", response_model=list[CategoryResponse])
def get_categories(
    principal: Principal = Depends(products_read_required),
    session: Session = Depends(get_db_session),
) -> list[CategoryResponse]:
    return [
        CategoryResponse.model_validate(row)
        for row in list_categories(session, principal.tenant.id)
    ]


@router.post(
    "/product-categories", response_model=CategoryResponse, status_code=status.HTTP_201_CREATED
)
def post_category(
    body: CategoryCreate,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(products_manage_required),
    session: Session = Depends(get_db_session),
) -> CategoryResponse:
    try:
        row = create_category(session, principal.tenant.id, body)
        _audit(session, request, principal, "product_category.create")
        session.commit()
        session.refresh(row)
    except IntegrityError:
        session.rollback()
        raise
    return CategoryResponse.model_validate(row)


@router.patch("/product-categories/{category_id}", response_model=CategoryResponse)
def patch_category(
    category_id: UUID,
    body: CategoryUpdate,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(products_manage_required),
    session: Session = Depends(get_db_session),
) -> CategoryResponse:
    row = update_category(session, principal.tenant.id, category_id, body)
    _audit(session, request, principal, "product_category.update")
    session.commit()
    session.refresh(row)
    return CategoryResponse.model_validate(row)


@router.get("/product-brands", response_model=list[BrandResponse])
def get_brands(
    principal: Principal = Depends(products_read_required),
    session: Session = Depends(get_db_session),
) -> list[BrandResponse]:
    return [BrandResponse.model_validate(row) for row in list_brands(session, principal.tenant.id)]


@router.post("/product-brands", response_model=BrandResponse, status_code=status.HTTP_201_CREATED)
def post_brand(
    body: BrandCreate,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(products_manage_required),
    session: Session = Depends(get_db_session),
) -> BrandResponse:
    row = create_brand(session, principal.tenant.id, body)
    _audit(session, request, principal, "product_brand.create")
    session.commit()
    session.refresh(row)
    return BrandResponse.model_validate(row)


@router.patch("/product-brands/{brand_id}", response_model=BrandResponse)
def patch_brand(
    brand_id: UUID,
    body: BrandUpdate,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(products_manage_required),
    session: Session = Depends(get_db_session),
) -> BrandResponse:
    row = update_brand(session, principal.tenant.id, brand_id, body)
    _audit(session, request, principal, "product_brand.update")
    session.commit()
    session.refresh(row)
    return BrandResponse.model_validate(row)


@router.get("/product-units", response_model=list[UnitResponse])
def get_units(
    principal: Principal = Depends(products_read_required),
    session: Session = Depends(get_db_session),
) -> list[UnitResponse]:
    return [UnitResponse.model_validate(row) for row in list_units(session, principal.tenant.id)]


@router.post("/product-units", response_model=UnitResponse, status_code=status.HTTP_201_CREATED)
def post_unit(
    body: UnitCreate,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(products_manage_required),
    session: Session = Depends(get_db_session),
) -> UnitResponse:
    row = create_unit(session, principal.tenant.id, body)
    _audit(session, request, principal, "product_unit.create")
    session.commit()
    session.refresh(row)
    return UnitResponse.model_validate(row)


@router.patch("/product-units/{unit_id}", response_model=UnitResponse)
def patch_unit(
    unit_id: UUID,
    body: UnitUpdate,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(products_manage_required),
    session: Session = Depends(get_db_session),
) -> UnitResponse:
    row = update_unit(session, principal.tenant.id, unit_id, body)
    _audit(session, request, principal, "product_unit.update")
    session.commit()
    session.refresh(row)
    return UnitResponse.model_validate(row)


@router.get("/products", response_model=ProductListResponse)
def get_products(
    search: str | None = None,
    category_id: UUID | None = None,
    brand_id: UUID | None = None,
    active: bool | None = None,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    principal: Principal = Depends(products_read_required),
    session: Session = Depends(get_db_session),
) -> ProductListResponse:
    items, total = list_products(
        session,
        principal.tenant.id,
        search=search,
        category_id=category_id,
        brand_id=brand_id,
        active=active,
        offset=offset,
        limit=limit,
    )
    return ProductListResponse(
        items=[ProductResponse.model_validate(row) for row in items],
        total=total,
    )


@router.get("/products/{product_id}", response_model=ProductResponse)
def get_product_detail(
    product_id: UUID,
    principal: Principal = Depends(products_read_required),
    session: Session = Depends(get_db_session),
) -> ProductResponse:
    return ProductResponse.model_validate(get_product(session, principal.tenant.id, product_id))


@router.post("/products", response_model=ProductResponse, status_code=status.HTTP_201_CREATED)
def post_product(
    body: ProductCreate,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(products_manage_required),
    session: Session = Depends(get_db_session),
) -> ProductResponse:
    try:
        row = create_product(session, principal.tenant.id, body)
        _audit(session, request, principal, "product.create")
        session.commit()
        session.refresh(row)
    except IntegrityError:
        session.rollback()
        raise
    return ProductResponse.model_validate(row)


@router.patch("/products/{product_id}", response_model=ProductResponse)
def patch_product(
    product_id: UUID,
    body: ProductUpdate,
    request: Request,
    principal: Principal = Depends(require_csrf),
    _: Principal = Depends(products_manage_required),
    session: Session = Depends(get_db_session),
) -> ProductResponse:
    try:
        row = update_product(session, principal.tenant.id, product_id, body)
        _audit(session, request, principal, "product.update")
        session.commit()
        session.refresh(row)
    except IntegrityError:
        session.rollback()
        raise
    return ProductResponse.model_validate(row)
