"""
Pure rule evaluation functions for eligibility.

Each function is deterministic: same inputs always produce the same output.
No I/O, no LLM, no external state.
"""

import uuid
from decimal import Decimal

from finoffer.modules.eligibility.schemas import CriterionResult


def evaluate_score(score_credito: int, score_minimo: int | None) -> CriterionResult:
    if score_minimo is None:
        return CriterionResult(rule="score_minimo", passed=True, detail="sem restrição de score")
    passed = score_credito >= score_minimo
    op = ">=" if passed else "<"
    detail = f"score {score_credito} {op} {score_minimo}"
    return CriterionResult(rule="score_minimo", passed=passed, detail=detail)


def evaluate_renda(renda_mensal: Decimal, renda_minima: float | None) -> CriterionResult:
    if renda_minima is None:
        return CriterionResult(rule="renda_minima", passed=True, detail="sem restrição de renda")
    renda_float = float(renda_mensal)
    passed = renda_float >= renda_minima
    detail = (
        f"renda {renda_float:.2f} >= {renda_minima:.2f}"
        if passed
        else f"renda {renda_float:.2f} < {renda_minima:.2f}"
    )
    return CriterionResult(rule="renda_minima", passed=passed, detail=detail)


def evaluate_segmento(segmento: str, segmentos_permitidos: list[str] | None) -> CriterionResult:
    if segmentos_permitidos is None:
        return CriterionResult(
            rule="segmentos_permitidos", passed=True, detail="sem restrição de segmento"
        )
    passed = segmento in segmentos_permitidos
    detail = (
        f"segmento {segmento} em {segmentos_permitidos}"
        if passed
        else f"segmento {segmento} não está em {segmentos_permitidos}"
    )
    return CriterionResult(rule="segmentos_permitidos", passed=passed, detail=detail)


def evaluate_historico(
    historico_produtos: list[str],
    historico_excluido: list[uuid.UUID] | None,
) -> CriterionResult:
    if historico_excluido is None:
        return CriterionResult(
            rule="historico_excluido", passed=True, detail="sem restrição de histórico"
        )
    historico_set = {uuid.UUID(str(v)) for v in historico_produtos}
    excluido_set = set(historico_excluido)
    conflitos = historico_set & excluido_set
    passed = len(conflitos) == 0
    detail = (
        "sem produto incompatível no histórico"
        if passed
        else f"produto(s) incompatível(eis) no histórico: {[str(c) for c in conflitos]}"
    )
    return CriterionResult(rule="historico_excluido", passed=passed, detail=detail)
