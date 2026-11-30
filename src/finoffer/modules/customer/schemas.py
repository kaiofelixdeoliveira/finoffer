import uuid
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator

from finoffer.modules.customer.models import Segmento


class CustomerCreate(BaseModel):
    model_config = {"extra": "ignore"}

    nome: str = Field(..., min_length=1, max_length=255)
    cpf_hash: str = Field(..., min_length=1, max_length=64)
    score_credito: int = Field(..., ge=0, le=1000)
    renda_mensal: Decimal = Field(..., gt=0)
    segmento: Segmento
    historico_produtos: list[uuid.UUID] = Field(default_factory=list)

    @field_validator("renda_mensal")
    @classmethod
    def renda_mensal_precision(cls, v: Decimal) -> Decimal:
        return round(v, 2)


class CustomerResponse(BaseModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    tenant_id: uuid.UUID
    nome: str
    cpf_hash: str
    score_credito: int
    renda_mensal: Decimal
    segmento: Segmento
    historico_produtos: list[uuid.UUID]

    @model_validator(mode="before")
    @classmethod
    def coerce_historico(cls, data: Any) -> Any:
        # JSON column stores UUID strings; convert to uuid.UUID on read
        if hasattr(data, "__dict__"):
            raw = getattr(data, "historico_produtos", None)
            if isinstance(raw, list):
                object.__setattr__(
                    data,
                    "historico_produtos",
                    [uuid.UUID(str(v)) if not isinstance(v, uuid.UUID) else v for v in raw],
                )
        return data


class CustomerListResponse(BaseModel):
    items: list[CustomerResponse]
    total: int
    page: int
    page_size: int
