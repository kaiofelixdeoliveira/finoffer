"""Tool loop in the chat service (ADR-015, ADR-016). The provider is scripted; no network call."""

import json
import uuid
from typing import Any

import pytest

from finoffer.modules.ai_assistant.providers.base import (
    LLMResponse,
    Message,
    ToolCall,
    ToolDefinition,
)
from finoffer.modules.ai_assistant.providers.mock import MockLLMProvider
from finoffer.modules.ai_assistant.rag.index import DocumentIndex
from finoffer.modules.ai_assistant.service import (
    MAX_LOOP_STEPS,
    NO_EVIDENCE,
    TOOL_LIMIT_REACHED,
    answer,
)
from finoffer.modules.ai_assistant.tools import catalog

TENANT_A = uuid.UUID("00000000-0000-0000-0000-00000000000a")
CUSTOMER = uuid.UUID("00000000-0000-0000-0000-0000000000c1")
QUESTION = "Qual a anuidade do Cartão Aurora?"


@pytest.fixture
def index() -> DocumentIndex:
    idx = DocumentIndex()
    idx.add_document(TENANT_A, "aurora", "Cartão Aurora: anuidade de R$ 120.")
    return idx


@pytest.fixture
def recorded(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Replaces list_offers with a fake that records the tenant it was called with."""
    calls: list[dict[str, Any]] = []

    async def fake_list_offers(args: Any, tenant_id: uuid.UUID, db: Any) -> dict[str, Any]:
        calls.append({"customer_id": args.customer_id, "tenant_id": tenant_id})
        return {"total_products": 1, "eligible_count": 1, "offers": [], "omitted_offers": 0}

    monkeypatch.setitem(catalog.CATALOG, "list_offers", (catalog.ListOffersArgs, fake_list_offers))
    return calls


def _call(args: dict[str, Any], call_id: str = "c1") -> ToolCall:
    return ToolCall(id=call_id, name="list_offers", arguments=args)


async def _ask(provider: MockLLMProvider, index: DocumentIndex) -> Any:
    return await answer(provider, index, TENANT_A, QUESTION, None, "req-1", db=object())  # type: ignore[arg-type]


async def test_tool_result_is_fed_back_and_final_answer_returned(
    index: DocumentIndex, recorded: list[dict[str, Any]]
) -> None:
    seen: list[list[Message]] = []

    def script(messages: list[Message], tools: list[ToolDefinition] | None) -> LLMResponse:
        seen.append(list(messages))
        if len(seen) == 1:
            return LLMResponse(content="", tool_calls=[_call({"customer_id": str(CUSTOMER)})])
        return LLMResponse(content="Você tem 0 ofertas no momento.")

    resp = await _ask(MockLLMProvider(script), index)

    assert resp.answer == "Você tem 0 ofertas no momento."
    assert recorded == [{"customer_id": CUSTOMER, "tenant_id": TENANT_A}]
    tool_msgs = [m for m in seen[1] if m.role == "tool"]
    assert len(tool_msgs) == 1 and tool_msgs[0].tool_call_id == "c1"
    assert json.loads(tool_msgs[0].content)["eligible_count"] == 1


async def test_model_supplied_tenant_id_is_rejected_and_handler_not_called(
    index: DocumentIndex, recorded: list[dict[str, Any]]
) -> None:
    seen: list[list[Message]] = []

    def script(messages: list[Message], tools: list[ToolDefinition] | None) -> LLMResponse:
        seen.append(list(messages))
        if len(seen) == 1:
            args = {"customer_id": str(CUSTOMER), "tenant_id": str(uuid.uuid4())}
            return LLMResponse(content="", tool_calls=[_call(args)])
        return LLMResponse(content="ok")

    await _ask(MockLLMProvider(script), index)

    assert recorded == []
    tool_msg = next(m for m in seen[1] if m.role == "tool")
    assert json.loads(tool_msg.content) == {"error": "invalid arguments"}


async def test_offered_tools_never_expose_tenant_id(index: DocumentIndex) -> None:
    offered: list[list[ToolDefinition] | None] = []

    def script(messages: list[Message], tools: list[ToolDefinition] | None) -> LLMResponse:
        offered.append(tools)
        return LLMResponse(content="ok")

    await _ask(MockLLMProvider(script), index)

    names = {t.name for t in offered[0] or []}
    assert names == {"list_offers", "check_eligibility", "get_application_status"}
    for tool in offered[0] or []:
        assert "tenant_id" not in json.dumps(tool.parameters)


async def test_step_limit_stops_a_model_that_never_finishes(
    index: DocumentIndex, recorded: list[dict[str, Any]]
) -> None:
    def always_calls(messages: list[Message], tools: list[ToolDefinition] | None) -> LLMResponse:
        return LLMResponse(content="", tool_calls=[_call({"customer_id": str(CUSTOMER)})])

    provider = MockLLMProvider(always_calls)
    resp = await _ask(provider, index)

    assert resp.answer == TOOL_LIMIT_REACHED
    assert len(provider.calls) == MAX_LOOP_STEPS


async def test_no_evidence_still_short_circuits_before_any_tool_call(
    recorded: list[dict[str, Any]],
) -> None:
    def spy(messages: list[Message], tools: list[ToolDefinition] | None) -> LLMResponse:
        raise AssertionError("LLM must not be called without evidence")

    resp = await answer(
        MockLLMProvider(spy),
        DocumentIndex(),
        TENANT_A,
        QUESTION,
        None,
        "req-2",
        db=object(),  # type: ignore[arg-type]
    )

    assert resp.answer == NO_EVIDENCE
    assert recorded == []
