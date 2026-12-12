"""Offline evaluation of the AI assistant (FR-16, ADR-009): versioned golden set + harness."""

from finoffer.modules.ai_assistant.evaluation.harness import (
    CategoryReport,
    EvaluationReport,
    Pricing,
    run_evaluation,
)
from finoffer.modules.ai_assistant.evaluation.models import (
    Category,
    GoldenCase,
    GoldenSet,
    GoldenSetError,
    load_golden_set,
)

__all__ = [
    "Category",
    "CategoryReport",
    "EvaluationReport",
    "GoldenCase",
    "GoldenSet",
    "GoldenSetError",
    "Pricing",
    "load_golden_set",
    "run_evaluation",
]
