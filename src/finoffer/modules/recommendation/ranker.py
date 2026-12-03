"""
Deterministic ranking algorithm for recommendation offers.

Pure functions only — no I/O, no side effects, no randomness.
Same inputs always produce the same score and ordering.
"""

from decimal import Decimal

from finoffer.modules.eligibility.schemas import EvaluationResponse
from finoffer.modules.product_catalog.schemas import EligibilityRules
from finoffer.modules.recommendation.schemas import OfferItem

# Fixed weights — sum to 1.0
_W_SCORE = 0.4
_W_RENDA = 0.3
_W_SEGMENTO = 0.2
_W_HISTORICO = 0.1


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, value))


def compute_score(
    score_credito: int,
    renda_mensal: Decimal,
    rules: EligibilityRules,
) -> float:
    total = 0.0

    # score_minimo: normalized margin over 1000-point scale
    if rules.score_minimo is not None:
        margin = (score_credito - rules.score_minimo) / 1000.0
        total += _W_SCORE * _clamp(margin)
    else:
        total += _W_SCORE

    # renda_minima: relative margin over client income
    renda = float(renda_mensal)
    if rules.renda_minima is not None:
        margin = (renda - rules.renda_minima) / renda if renda > 0 else 0.0
        total += _W_RENDA * _clamp(margin)
    else:
        total += _W_RENDA

    # segmentos_permitidos: binary — criterion already passed to reach this function
    total += _W_SEGMENTO

    # historico_excluido: binary — criterion already passed to reach this function
    total += _W_HISTORICO

    return _clamp(total)


def rank_offers(
    score_credito: int,
    renda_mensal: Decimal,
    eligible_results: list[tuple[EvaluationResponse, str, str, EligibilityRules]],
) -> list[OfferItem]:
    """Return eligible offers sorted by score descending.

    Args:
        score_credito: customer credit score
        renda_mensal: customer monthly income
        eligible_results: list of (evaluation, product_name, product_tipo, rules)
                          — only eligible evaluations should be passed
    """
    items: list[OfferItem] = []
    for result, product_name, product_tipo, rules in eligible_results:
        score = compute_score(score_credito, renda_mensal, rules)
        items.append(
            OfferItem(
                product_id=result.product_id,
                product_name=product_name,
                product_tipo=product_tipo,
                eligible=True,
                score=score,
                criteria=result.criteria,
            )
        )
    items.sort(key=lambda x: x.score, reverse=True)
    return items
