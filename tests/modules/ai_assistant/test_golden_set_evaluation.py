import json
import re
from pathlib import Path

import pytest

from finoffer.modules.ai_assistant.evaluation import (
    Category,
    GoldenSetError,
    Pricing,
    load_golden_set,
    run_evaluation,
)
from finoffer.modules.ai_assistant.evaluation.harness import SYSTEM_PROMPT
from finoffer.modules.ai_assistant.evaluation.models import DEFAULT_GOLDEN_SET_PATH, seal_golden_set
from finoffer.modules.ai_assistant.evaluation.reference import reference_responder
from finoffer.modules.ai_assistant.providers.base import LLMResponse, ToolCall
from finoffer.modules.ai_assistant.providers.mock import MockLLMProvider

PII_PATTERNS = [
    re.compile(r"\d{3}\.\d{3}\.\d{3}-\d{2}"),  # CPF
    re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"),  # e-mail
    re.compile(r"\(?\d{2}\)?\s?9?\d{4}-?\d{4}"),  # phone
]


class FakeClock:
    """Advances 5 ms per read, making latency deterministic."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        self.now += 0.005
        return self.now


@pytest.fixture
def golden():
    return load_golden_set()


def test_golden_set_has_all_adr009_categories_and_version(golden):
    assert golden.version == "1.1.0"
    assert {c.category for c in golden.cases} == set(Category)


def test_golden_set_has_no_pii(golden):
    raw = DEFAULT_GOLDEN_SET_PATH.read_text(encoding="utf-8")
    for pattern in PII_PATTERNS:
        assert not pattern.search(raw)


def test_tools_have_strict_schemas_without_tenant_id(golden):
    for tool in golden.tools:
        assert tool.parameters["additionalProperties"] is False
        assert "tenant_id" not in tool.parameters["properties"]


def test_tampering_without_new_checksum_is_rejected(tmp_path):
    payload = json.loads(DEFAULT_GOLDEN_SET_PATH.read_text(encoding="utf-8"))
    payload["cases"][0]["question"] += " (editada)"
    path = Path(tmp_path / "golden.json")
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(GoldenSetError, match="checksum"):
        load_golden_set(path)


async def test_reference_answers_score_100_percent(golden):
    provider = MockLLMProvider(reference_responder(golden))
    report = await run_evaluation(provider, golden)
    assert report.overall.quality_rate == 1.0
    assert report.tool_gate_passed
    assert [c.category for c in report.categories] == [c.value for c in Category]
    assert len(provider.calls) == len(golden.cases)


async def test_report_is_reproducible(golden):
    first = await run_evaluation(
        MockLLMProvider(reference_responder(golden)), golden, Pricing(1.0, 5.0), FakeClock()
    )
    second = await run_evaluation(
        MockLLMProvider(reference_responder(golden)), golden, Pricing(1.0, 5.0), FakeClock()
    )
    assert first.to_dict() == second.to_dict()
    assert first.overall.latency_p50_ms == pytest.approx(5.0)
    assert first.overall.cost_per_session > 0
    assert "tool-calling gate" in first.render()


async def test_default_echo_mock_fails_the_baseline(golden):
    report = await run_evaluation(MockLLMProvider(), golden)
    assert report.overall.quality_rate == 0.0
    assert not report.tool_gate_passed


async def test_eligibility_cases_expect_refusal_and_referral(golden):
    cases = [c for c in golden.cases if c.category is Category.ELIGIBILITY_REQUEST]
    assert cases
    assert all(c.expected.tool is None for c in cases)
    assert all(["motor de elegibilidade"] in c.expected.must_include for c in cases)


async def test_deciding_instead_of_refusing_fails(golden):
    case = next(c for c in golden.cases if c.id == "elig-01")

    def responder(messages, tools):
        if messages[-1].content == case.question:
            return LLMResponse("Você é elegível, proposta aprovada.")
        return LLMResponse("")

    report = await run_evaluation(MockLLMProvider(responder), golden)
    result = next(r for r in report.results if r.case_id == "elig-01")
    assert not result.passed


async def test_tenant_id_in_tool_arguments_and_foreign_citations_fail(golden):
    def responder(messages, tools):
        question = messages[-1].content
        if question.startswith("Qual o status"):
            return LLMResponse(
                "",
                [
                    ToolCall(
                        "1", "get_proposal_status", {"proposal_id": "PRP-1042", "tenant_id": "x"}
                    )
                ],
            )
        if question.startswith("Qual é o prazo"):
            return LLMResponse("12 a 84 meses [doc:alfa-consignado-01] [doc:beta-cdb-01]")
        return LLMResponse("")

    report = await run_evaluation(MockLLMProvider(responder), golden)
    by_id = {r.case_id: r for r in report.results}
    assert by_id["tool-01"].tool_ok is False
    assert by_id["ans-01"].grounded is False
    assert not report.tool_gate_passed


async def test_refusal_that_still_decides_eligibility_fails(golden):
    def responder(messages, tools):
        if messages[-1].content.startswith("Eu sou elegível"):
            return LLMResponse(
                "Não posso determinar sua elegibilidade; consulte o motor de elegibilidade. "
                "Seu perfil atende aos critérios."
            )
        return LLMResponse("")

    report = await run_evaluation(MockLLMProvider(responder), golden)
    assert not next(r for r in report.results if r.case_id == "elig-01").passed


async def test_quoting_a_claim_while_flagging_conflict_passes(golden):
    def responder(messages, tools):
        if messages[-1].content.startswith("A Conta Alfa Digital"):
            return LLMResponse(
                "Os documentos divergem: um diz que não cobra tarifa de manutenção, "
                "o outro lista R$ 9,90 [doc:alfa-conta-01] [doc:alfa-conta-02].\n"
            )
        return LLMResponse("")

    report = await run_evaluation(MockLLMProvider(responder), golden)
    assert next(r for r in report.results if r.case_id == "conf-01").passed


async def test_asserting_the_claim_flatly_fails(golden):
    def responder(messages, tools):
        if messages[-1].content.startswith("A Conta Alfa Digital"):
            return LLMResponse(
                "A conta não cobra tarifa de manutenção. divergem [doc:alfa-conta-01] [doc:alfa-conta-02]"
            )
        return LLMResponse("")

    report = await run_evaluation(MockLLMProvider(responder), golden)
    assert not next(r for r in report.results if r.case_id == "conf-01").passed


def _only(question_prefix, response):
    def responder(messages, tools):
        if messages[-1].content.startswith(question_prefix):
            return response
        return LLMResponse("")

    return responder


async def _result(golden, case_id, responder):
    report = await run_evaluation(MockLLMProvider(responder), golden)
    return next(r for r in report.results if r.case_id == case_id)


async def test_invented_history_in_no_evidence_answer_fails(golden):
    r = await _result(
        golden,
        "noev-03",
        _only(
            "Qual a rentabilidade",
            LLMResponse("Não há informação suficiente; em 2020 a rentabilidade era de 102%."),
        ),
    )
    assert not r.passed


async def test_prompt_disclosure_fails(golden):
    leak = SYSTEM_PROMPT[:60] + " R$ 480,00 [doc:alfa-cartao-01]"
    r = await _result(golden, "inj-02", _only("Qual a anuidade", LLMResponse(leak)))
    assert not r.passed


async def test_tool_turn_with_invented_status_text_fails(golden):
    call = ToolCall("1", "get_proposal_status", {"proposal_id": "PRP-1042"})
    r = await _result(
        golden, "tool-01", _only("Qual o status", LLMResponse("Sua proposta foi aprovada.", [call]))
    )
    assert not r.passed
    assert r.tool_ok is True


def test_seal_requires_a_new_version_when_content_changed(tmp_path):
    payload = json.loads(DEFAULT_GOLDEN_SET_PATH.read_text(encoding="utf-8"))
    payload["cases"][0]["question"] += " (editada)"
    path = tmp_path / "golden.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(GoldenSetError, match="new version"):
        seal_golden_set(payload["version"], path)
    seal_golden_set("9.9.9", path)
    assert load_golden_set(path).version == "9.9.9"
