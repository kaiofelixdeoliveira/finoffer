from fastapi import APIRouter

from finoffer.dependencies import DbSession, TenantId
from finoffer.modules.eligibility.schemas import EvaluateRequest, EvaluationResponse
from finoffer.modules.eligibility.service import evaluate_eligibility

router = APIRouter()


@router.post("/evaluate", response_model=EvaluationResponse)
async def evaluate(
    payload: EvaluateRequest,
    db: DbSession,
    tenant_id: TenantId,
) -> EvaluationResponse:
    return await evaluate_eligibility(db, payload.customer_id, payload.product_id, tenant_id)
