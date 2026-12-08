from fastapi import APIRouter, HTTPException, status

from finoffer.dependencies import DbSession, TenantId
from finoffer.modules.offer_management import service
from finoffer.modules.offer_management.schemas import OfferEventCreate, OfferEventResponse

router = APIRouter()

EVENT_VIEWED = "offer_viewed"
EVENT_CLICKED = "offer_clicked"


@router.post(
    "/impressions",
    response_model=OfferEventResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def record_impression(
    payload: OfferEventCreate,
    db: DbSession,
    tenant_id: TenantId,
) -> OfferEventResponse:
    return await _record(payload, db, tenant_id, EVENT_VIEWED)


@router.post(
    "/clicks",
    response_model=OfferEventResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def record_click(
    payload: OfferEventCreate,
    db: DbSession,
    tenant_id: TenantId,
) -> OfferEventResponse:
    return await _record(payload, db, tenant_id, EVENT_CLICKED)


async def _record(
    payload: OfferEventCreate,
    db: DbSession,
    tenant_id: TenantId,
    event_type: str,
) -> OfferEventResponse:
    event = await service.record_event(db, payload, tenant_id, event_type)
    if event is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Customer or product not found",
        )
    return OfferEventResponse(id=event.id, event_type=event.event_type)
