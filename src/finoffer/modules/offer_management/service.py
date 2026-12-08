import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from finoffer.modules.customer.models import Customer
from finoffer.modules.offer_management.models import OfferEvent
from finoffer.modules.offer_management.schemas import OfferEventCreate
from finoffer.modules.product_catalog.models import Product


async def _exists_in_tenant(
    db: AsyncSession,
    model: type[Customer] | type[Product],
    entity_id: uuid.UUID,
    tenant_id: uuid.UUID,
) -> bool:
    result = await db.execute(
        select(model.id).where(model.id == entity_id, model.tenant_id == tenant_id)
    )
    return result.scalar_one_or_none() is not None


async def record_event(
    db: AsyncSession,
    payload: OfferEventCreate,
    tenant_id: uuid.UUID,
    event_type: str,
) -> OfferEvent | None:
    if not await _exists_in_tenant(db, Customer, payload.customer_id, tenant_id):
        return None
    if not await _exists_in_tenant(db, Product, payload.product_id, tenant_id):
        return None

    event = OfferEvent(
        tenant_id=tenant_id,
        customer_id=payload.customer_id,
        product_id=payload.product_id,
        recommendation_id=payload.recommendation_id,
        event_type=event_type,
        position=payload.position,
        channel=payload.channel,
    )
    db.add(event)
    await db.flush()
    await db.refresh(event)
    return event
