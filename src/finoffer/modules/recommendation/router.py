import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from finoffer.dependencies import DbSession, TenantId
from finoffer.modules.recommendation import service
from finoffer.modules.recommendation.schemas import RecommendationResponse

router = APIRouter()


@router.get("", response_model=RecommendationResponse)
async def get_offers(
    customer_id: Annotated[uuid.UUID, Query()],
    tenant_id: TenantId,
    session: DbSession,
) -> RecommendationResponse:
    return await service.get_offers(
        customer_id=customer_id,
        tenant_id=tenant_id,
        session=session,
    )
