from decimal import Decimal
from enum import StrEnum
from typing import Any

from sqlalchemy import JSON, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from finoffer.shared.base import TenantBase


class Segmento(StrEnum):
    varejo = "varejo"
    premium = "premium"
    pme = "pme"


class Customer(TenantBase):
    __tablename__ = "customers"

    nome: Mapped[str] = mapped_column(String(255), nullable=False)
    cpf_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    score_credito: Mapped[int] = mapped_column(nullable=False)
    renda_mensal: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    segmento: Mapped[str] = mapped_column(String(16), nullable=False)
    # Stored as JSON array of UUID strings; compatible with SQLite (tests) and PostgreSQL
    historico_produtos: Mapped[list[Any]] = mapped_column(
        JSON,
        nullable=False,
        default=list,
    )
