import uuid

from fastapi import APIRouter, HTTPException, Query, status

from finoffer.dependencies import DbSession, TenantId
from finoffer.modules.customer.schemas import (
    CustomerCreate,
    CustomerListResponse,
    CustomerResponse,
)
from finoffer.modules.customer.service import (
    create_customer,
    get_customer,
    list_customers,
)

router = APIRouter()


@router.post("", response_model=CustomerResponse, status_code=status.HTTP_201_CREATED)
async def create(
    payload: CustomerCreate,
    db: DbSession,
    tenant_id: TenantId,
) -> CustomerResponse:
    customer = await create_customer(db, payload, tenant_id)
    return CustomerResponse.model_validate(customer)


@router.get("/{customer_id}", response_model=CustomerResponse)
async def get_by_id(
    customer_id: uuid.UUID,
    db: DbSession,
    tenant_id: TenantId,
) -> CustomerResponse:
    customer = await get_customer(db, customer_id, tenant_id)
    if customer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found")
    return CustomerResponse.model_validate(customer)


@router.get("", response_model=CustomerListResponse)
async def list_all(
    db: DbSession,
    tenant_id: TenantId,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> CustomerListResponse:
    items, total = await list_customers(db, tenant_id, page, page_size)
    return CustomerListResponse(
        items=[CustomerResponse.model_validate(c) for c in items],
        total=total,
        page=page,
        page_size=page_size,
    )
