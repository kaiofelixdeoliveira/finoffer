"""
Deterministic eligibility engine.

Rules are evaluated in-process, without LLM involvement.
Results are reproducible: same inputs always produce the same output.
"""

import uuid

from finoffer.modules.customer.models import Customer
from finoffer.modules.eligibility.rules import (
    evaluate_historico,
    evaluate_renda,
    evaluate_score,
    evaluate_segmento,
)
from finoffer.modules.eligibility.schemas import EvaluationResponse
from finoffer.modules.product_catalog.schemas import EligibilityRules


def evaluate(
    customer: Customer,
    rules: EligibilityRules,
    customer_id: uuid.UUID,
    product_id: uuid.UUID,
) -> EvaluationResponse:
    criteria = [
        evaluate_score(customer.score_credito, rules.score_minimo),
        evaluate_renda(customer.renda_mensal, rules.renda_minima),
        evaluate_segmento(customer.segmento, rules.segmentos_permitidos),
        evaluate_historico(
            [str(v) for v in customer.historico_produtos],
            rules.historico_excluido,
        ),
    ]
    eligible = all(c.passed for c in criteria)
    return EvaluationResponse(
        eligible=eligible,
        customer_id=customer_id,
        product_id=product_id,
        criteria=criteria,
    )
