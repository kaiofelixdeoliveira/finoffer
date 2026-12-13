"""
Per-tenant assistant metrics (AIA-07, FR-16, C-PII).

Takes primitives only (no messages, prompts, answers or customer ids), so personal data cannot
reach a metric label by construction. Cost uses rates injected by the caller; there is no default
price table because the model is chosen by ADR-009 and prices change.
"""

import uuid
from dataclasses import dataclass
from typing import Final

from finoffer.config import settings
from finoffer.shared import metrics
from finoffer.shared.metrics import tenant_attributes

OTHER: Final = "other"

# Bounded label values. Anything outside these sets is recorded as ``other`` so a caller can
# never turn request data or exception text into a metric label (C-PII, cardinality).
LLM_OUTCOMES: Final = frozenset({"ok", "rate_limited", "unavailable", "error"})
SESSION_OUTCOMES: Final = frozenset({"answered", "refused", "insufficient_evidence", "failed"})
MODELS: set[str] = set()


def register_model(name: str) -> None:
    """Allow ``name`` as a ``model`` label. Called once per model at startup, from config."""
    MODELS.add(name)


def _allowed_models() -> set[str]:
    """The configured model is always allowed, so the model dimension survives by default."""
    return MODELS | {settings.llm_model}


def _bounded(value: str, allowed: "frozenset[str] | set[str]") -> str:
    return value if value in allowed else OTHER


@dataclass(frozen=True)
class TokenPricing:
    """USD per one million tokens."""

    input_per_million: float
    output_per_million: float

    def cost(self, input_tokens: int, output_tokens: int) -> float:
        return (
            input_tokens * self.input_per_million + output_tokens * self.output_per_million
        ) / 1_000_000


def record_llm_call(
    tenant_id: uuid.UUID | str,
    *,
    model: str,
    outcome: str,
    duration_seconds: float,
    input_tokens: int = 0,
    output_tokens: int = 0,
    pricing: TokenPricing | None = None,
) -> float:
    """Record one provider call; return its estimated cost (0.0 without pricing)."""
    m = metrics.app_metrics
    base = {**tenant_attributes(tenant_id), "model": _bounded(model, _allowed_models())}
    m.assistant_llm_calls.add(1, {**base, "outcome": _bounded(outcome, LLM_OUTCOMES)})
    m.assistant_llm_duration.record(duration_seconds, base)
    if input_tokens:
        m.assistant_llm_tokens.add(input_tokens, {**base, "direction": "input"})
    if output_tokens:
        m.assistant_llm_tokens.add(output_tokens, {**base, "direction": "output"})
    cost = pricing.cost(input_tokens, output_tokens) if pricing else 0.0
    if cost:
        m.assistant_cost.add(cost, base)
    return cost


def record_session(tenant_id: uuid.UUID | str, *, outcome: str) -> None:
    metrics.app_metrics.assistant_sessions.add(
        1, {**tenant_attributes(tenant_id), "outcome": _bounded(outcome, SESSION_OUTCOMES)}
    )
