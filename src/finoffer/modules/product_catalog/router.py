import uuid

from fastapi import APIRouter, HTTPException, Query, status

from finoffer.dependencies import DbSession, TenantId
from finoffer.modules.product_catalog.schemas import (
    ProductCreate,
    ProductListResponse,
    ProductResponse,
)
from finoffer.modules.product_catalog.service import (
    create_product,
    get_product,
    list_products,
)

router = APIRouter()


@router.post("", response_model=ProductResponse, status_code=status.HTTP_201_CREATED)
async def create(
    payload: ProductCreate,
    db: DbSession,
    tenant_id: TenantId,
) -> ProductResponse:
    try:
        product = await create_product(db, payload, tenant_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A product with this slug already exists for this tenant",
        ) from exc
    return ProductResponse.model_validate(product)


@router.get("/{product_id}", response_model=ProductResponse)
async def get_by_id(
    product_id: uuid.UUID,
    db: DbSession,
    tenant_id: TenantId,
) -> ProductResponse:
    product = await get_product(db, product_id, tenant_id)
    if product is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    return ProductResponse.model_validate(product)


@router.get("", response_model=ProductListResponse)
async def list_all(
    db: DbSession,
    tenant_id: TenantId,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> ProductListResponse:
    items, total = await list_products(db, tenant_id, page, page_size)
    return ProductListResponse(
        items=[ProductResponse.model_validate(p) for p in items],
        total=total,
        page=page,
        page_size=page_size,
    )
