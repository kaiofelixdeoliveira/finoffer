import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from finoffer.modules.customer.models import Customer
from finoffer.modules.customer.schemas import CustomerCreate


async def create_customer(
    db: AsyncSession,
    payload: CustomerCreate,
    tenant_id: uuid.UUID,
) -> Customer:
    customer = Customer(
        tenant_id=tenant_id,
        nome=payload.nome,
        cpf_hash=payload.cpf_hash,
        score_credito=payload.score_credito,
        renda_mensal=payload.renda_mensal,
        segmento=payload.segmento.value,
        historico_produtos=[str(uid) for uid in payload.historico_produtos],
    )
    db.add(customer)
    await db.flush()
    await db.refresh(customer)
    return customer


async def get_customer(
    db: AsyncSession,
    customer_id: uuid.UUID,
    tenant_id: uuid.UUID,
) -> Customer | None:
    result = await db.execute(
        select(Customer).where(
            Customer.id == customer_id,
            Customer.tenant_id == tenant_id,
        )
    )
    return result.scalar_one_or_none()


async def list_customers(
    db: AsyncSession,
    tenant_id: uuid.UUID,
    page: int,
    page_size: int,
) -> tuple[list[Customer], int]:
    offset = (page - 1) * page_size
    total_result = await db.execute(
        select(func.count()).select_from(Customer).where(Customer.tenant_id == tenant_id)
    )
    total = total_result.scalar_one()
    items_result = await db.execute(
        select(Customer)
        .where(Customer.tenant_id == tenant_id)
        .offset(offset)
        .limit(page_size)
        .order_by(Customer.created_at.desc())
    )
    return list(items_result.scalars().all()), total
