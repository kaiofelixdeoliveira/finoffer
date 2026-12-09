import uuid
from datetime import datetime

from pydantic import BaseModel


class ApplicationCreate(BaseModel):
    model_config = {"extra": "ignore"}

    customer_id: uuid.UUID
    product_id: uuid.UUID
    recommendation_id: uuid.UUID | None = None


class ApplicationCreatedResponse(BaseModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    status: str


class ApplicationResponse(BaseModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    customer_id: uuid.UUID
    product_id: uuid.UUID
    status: str
    created_at: datetime
    updated_at: datetime
