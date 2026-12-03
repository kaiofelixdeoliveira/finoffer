import uuid

from pydantic import BaseModel

from finoffer.modules.eligibility.schemas import CriterionResult


class OfferItem(BaseModel):
    product_id: uuid.UUID
    product_name: str
    product_tipo: str
    eligible: bool
    score: float
    criteria: list[CriterionResult]


class RecommendationResponse(BaseModel):
    customer_id: uuid.UUID
    total_products: int
    eligible_count: int
    coverage_ratio: float
    offers: list[OfferItem]
