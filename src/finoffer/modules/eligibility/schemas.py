import uuid

from pydantic import BaseModel


class EvaluateRequest(BaseModel):
    model_config = {"extra": "ignore"}

    customer_id: uuid.UUID
    product_id: uuid.UUID


class CriterionResult(BaseModel):
    rule: str
    passed: bool
    detail: str


class EvaluationResponse(BaseModel):
    eligible: bool
    customer_id: uuid.UUID
    product_id: uuid.UUID
    criteria: list[CriterionResult]
