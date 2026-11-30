import uuid
from typing import Any

from pydantic import BaseModel, Field, model_validator

from finoffer.modules.product_catalog.models import TipoProduto


class EligibilityRules(BaseModel):
    model_config = {"extra": "ignore"}

    score_minimo: int | None = None
    renda_minima: float | None = None
    segmentos_permitidos: list[str] | None = None
    historico_excluido: list[uuid.UUID] | None = None


class ProductCreate(BaseModel):
    model_config = {"extra": "ignore"}

    nome: str = Field(..., min_length=1, max_length=255)
    slug: str = Field(..., min_length=1, max_length=128)
    tipo: TipoProduto
    descricao: str | None = Field(default=None, max_length=1024)
    eligibility_rules: EligibilityRules = Field(default_factory=EligibilityRules)


class ProductResponse(BaseModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    tenant_id: uuid.UUID
    nome: str
    slug: str
    tipo: TipoProduto
    descricao: str | None
    eligibility_rules: EligibilityRules

    @model_validator(mode="before")
    @classmethod
    def coerce_eligibility_rules(cls, data: Any) -> Any:
        # JSON column returns a dict; coerce historico_excluido UUIDs on read
        if hasattr(data, "__dict__"):
            raw = getattr(data, "eligibility_rules", None)
            if isinstance(raw, dict):
                excluido = raw.get("historico_excluido")
                if isinstance(excluido, list):
                    raw["historico_excluido"] = [
                        uuid.UUID(str(v)) if not isinstance(v, uuid.UUID) else v for v in excluido
                    ]
        return data


class ProductListResponse(BaseModel):
    items: list[ProductResponse]
    total: int
    page: int
    page_size: int
