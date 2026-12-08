import uuid

from pydantic import BaseModel, Field


class OfferEventCreate(BaseModel):
    model_config = {"extra": "ignore"}

    customer_id: uuid.UUID
    product_id: uuid.UUID
    recommendation_id: uuid.UUID | None = None
    position: int = Field(..., ge=1)
    channel: str = Field(default="api", min_length=1, max_length=32)


class OfferEventResponse(BaseModel):
    id: uuid.UUID
    event_type: str
