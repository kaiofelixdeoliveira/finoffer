from enum import StrEnum
from typing import Any

from sqlalchemy import JSON, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from finoffer.shared.base import TenantBase


class TipoProduto(StrEnum):
    credito_pessoal = "credito_pessoal"
    credito_consignado = "credito_consignado"
    cartao = "cartao"
    investimento = "investimento"


class Product(TenantBase):
    __tablename__ = "products"
    __table_args__ = (UniqueConstraint("tenant_id", "slug", name="uq_products_tenant_slug"),)

    nome: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(128), nullable=False)
    tipo: Mapped[str] = mapped_column(String(32), nullable=False)
    descricao: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    # Stored as JSON; compatible with SQLite (tests) and PostgreSQL
    eligibility_rules: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
    )
