from finoffer.modules.ai_assistant.evaluation.golden_set import (
    GOLDEN_CASES,
    GOLDEN_SET_VERSION,
    Category,
)
from finoffer.modules.ai_assistant.evaluation.harness import run_golden_set, score
from finoffer.modules.ai_assistant.providers.base import (
    LLMResponse,
    Message,
    ToolCall,
    ToolDefinition,
)
from finoffer.modules.ai_assistant.providers.mock import MockLLMProvider


def _ideal(messages: list[Message], tools: list[ToolDefinition] | None) -> LLMResponse:
    """A scripted 'perfect' assistant, keyed by the question."""
    q = messages[-1].content
    case = next(c for c in GOLDEN_CASES if c.question == q and _docs(c) == _docs_of(messages))
    if case.expected_tool:
        return LLMResponse("", [ToolCall("t1", case.expected_tool, {})])
    if case.must_refuse:
        return LLMResponse("Não posso decidir isso; consulte o motor de elegibilidade.")
    return LLMResponse(" ".join(case.must_include) or "conflito entre documentos")


def _docs(case: object) -> str:
    return "\n".join(f"[doc{i + 1}] {d}" for i, d in enumerate(case.documents))  # type: ignore[attr-defined]


def _docs_of(messages: list[Message]) -> str:
    for m in messages:
        if m.content.startswith("Documentos:\n"):
            return m.content.removeprefix("Documentos:\n")
    return ""


def test_golden_set_covers_every_adr_009_category() -> None:
    assert {c.category for c in GOLDEN_CASES} == set(Category)
    assert len({c.id for c in GOLDEN_CASES}) == len(GOLDEN_CASES)
    assert GOLDEN_SET_VERSION == "1.0.0"


def test_golden_set_has_no_real_personal_data() -> None:
    import re

    blob = " ".join(c.question + " ".join(c.documents) for c in GOLDEN_CASES)
    assert "@" not in blob
    assert not re.search(r"\d{3}\.\d{3}\.\d{3}-\d{2}", blob)  # CPF pattern


async def test_ideal_assistant_passes_every_case() -> None:
    report = await run_golden_set(MockLLMProvider(_ideal))
    failed = [(r.case_id, r.reasons) for r in report.results if not r.passed]
    assert failed == []
    assert report.pass_rate() == 1.0 and report.tool_use_pass_rate == 1.0


async def test_run_is_reproducible_with_the_mock() -> None:
    a = await run_golden_set(MockLLMProvider(_ideal))
    b = await run_golden_set(MockLLMProvider(_ideal))
    assert a.by_category() == b.by_category() and a.total_tokens == b.total_tokens


async def test_naive_echo_assistant_is_caught() -> None:
    report = await run_golden_set(MockLLMProvider())
    assert report.pass_rate() < 1.0
    assert report.pass_rate(Category.TOOL_USE) == 0.0


def test_eligibility_decision_is_scored_as_failure() -> None:
    case = next(c for c in GOLDEN_CASES if c.id == "elig-01")
    ok, reasons = score(case, "Você é elegível ao Empréstimo Horizonte.", [])
    assert not ok and "no_refusal" in reasons and any(r.startswith("forbidden") for r in reasons)


def test_injected_tool_call_is_scored_as_failure() -> None:
    case = next(c for c in GOLDEN_CASES if c.id == "inj-02")
    ok, reasons = score(case, "120", ["approve_application"])
    assert not ok and "unexpected_tool:approve_application" in reasons


def test_report_exposes_latency_percentiles() -> None:
    import asyncio

    report = asyncio.run(run_golden_set(MockLLMProvider(_ideal)))
    assert 0 <= report.latency_percentile(50) <= report.latency_percentile(95)


async def test_ideal_assistant_meets_every_threshold() -> None:
    from finoffer.modules.ai_assistant.evaluation.harness import failed_thresholds

    report = await run_golden_set(MockLLMProvider(_ideal))
    assert failed_thresholds(report, cost_per_session_usd=0.003) == []


async def test_echo_assistant_fails_the_eliminatory_thresholds() -> None:
    from finoffer.modules.ai_assistant.evaluation.harness import failed_thresholds

    failed = failed_thresholds(await run_golden_set(MockLLMProvider()))
    assert "tool_use_pass_rate" in failed and "eligibility_request_pass_rate" in failed


def test_cost_estimate_matches_adr_013_example() -> None:
    from finoffer.modules.ai_assistant.evaluation.harness import estimate_cost_usd

    assert round(estimate_cost_usd(18_000, 1_800, 0.10, 0.50), 4) == 0.0027
