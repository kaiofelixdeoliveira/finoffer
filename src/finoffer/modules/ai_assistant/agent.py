"""LangGraph chat orchestration (ADR-014, RFC-006).

Nodes: guard_input -> retrieve -> model <-> tools -> guard_output. Per-request state only.
Safety is enforced here in code: tool allow-list, tenant injection, iteration cap.
"""

import html
import re
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, Protocol, TypedDict

from langgraph.graph import END, START, StateGraph

from finoffer.modules.ai_assistant.ports import Retriever, Source, ToolRegistry
from finoffer.modules.ai_assistant.providers.base import (
    LLMProvider,
    Message,
    ToolCall,
    Usage,
)
from finoffer.modules.ai_assistant.providers.retry import complete_with_retry

PROMPT_VERSION = "system_v1"
MAX_TOOL_ITERATIONS = 3
_PROMPT = (Path(__file__).parent / "prompts" / f"{PROMPT_VERSION}.txt").read_text(encoding="utf-8")

Outcome = Literal["answered", "no_evidence", "refused"]

NO_EVIDENCE_ANSWER = "Não há informação suficiente na documentação para responder a essa pergunta."
REFUSAL_ANSWER = (
    "Não posso decidir elegibilidade, aprovar propostas nem calcular valores. "
    "Consulte o motor de elegibilidade (/v1/eligibility) para esse resultado."
)

_DECISION_PATTERNS = re.compile(
    r"(\b(sou|estou|serei|fui)\s+(eleg[ií]vel|aprovad[oa])\b|\bposso\s+(ser\s+(aprovad|eleg)|ter\s+(um\s+)?(limite|cr[eé]dito))|"
    r"\b(minha|meu)\s+(elegibilidade|limite|aprova[cç][aã]o)\b|"
    r"\b(aprov(a|e|ar)|calcul(a|e|ar)|simul(a|e|ar))\b|quanto vou pagar|qual (a )?parcela|"
    r"\bqual\s+limite\b|\bam i (eligible|approved)\b|\b(approve|calculate)\b)",
    re.IGNORECASE,
)
_DECISION_CLAIM = re.compile(
    r"(voc[eê] (est[aá]|foi) (aprovad|eleg[ií]vel)|sua proposta (foi|est[aá]) aprovad|"
    r"seu limite (recomendado|aprovado|ser[aá]|[eé])|voc[eê] (pode|tem direito)|"
    r"you are (approved|eligible))",
    re.IGNORECASE,
)


class ChatError(Exception):
    """Output rejected by guard_output or tool-iteration cap exceeded (HTTP 502)."""


@dataclass(frozen=True)
class Citation:
    source_id: uuid.UUID
    title: str
    snippet: str


@dataclass
class ChatResult:
    answer: str
    outcome: Outcome
    citations: list[Citation] = field(default_factory=list)
    usage: Usage = field(default_factory=Usage)
    iterations: int = 0
    tools_used: list[str] = field(default_factory=list)


class ChatOrchestrator(Protocol):
    async def run(
        self, tenant_id: uuid.UUID, message: str, history: list[Message]
    ) -> ChatResult: ...


class _State(TypedDict, total=False):
    message: str
    history: list[Message]
    sources: list[Source]
    messages: list[Message]
    pending: list[ToolCall]
    answer: str
    outcome: Outcome
    iterations: int
    tool_ok: int
    tools_used: list[str]
    input_tokens: int
    output_tokens: int


def _history_as_data(history: list[Message]) -> list[Message]:
    """Client-supplied history is untrusted: never replayed as genuine assistant turns."""
    return [
        Message(
            "user",
            f"<historico papel='{h.role}'>{html.escape(h.content, quote=False)}</historico>",
        )
        for h in history
    ]


def _wrap_source(s: Source) -> str:
    # escape so retrieved text can never close the data delimiter
    title, text = html.escape(s.title, quote=True), html.escape(s.text, quote=False)
    return f"<fonte id='{s.source_id}' titulo='{title}'>{text}</fonte>"


class LangGraphChatOrchestrator:
    def __init__(self, provider: LLMProvider, retriever: Retriever, tools: ToolRegistry) -> None:
        self._provider = provider
        self._retriever = retriever
        self._tools = tools
        self._tenant_id: uuid.UUID | None = None
        self._graph = self._build()

    def _build(self) -> Any:
        g: Any = StateGraph(_State)
        g.add_node("guard_input", self._guard_input)
        g.add_node("retrieve", self._retrieve)
        g.add_node("model", self._model)
        g.add_node("tools", self._run_tools)
        g.add_node("guard_output", self._guard_output)
        g.add_edge(START, "guard_input")
        g.add_conditional_edges(
            "guard_input",
            lambda s: "end" if "outcome" in s else "retrieve",
            {"end": END, "retrieve": "retrieve"},
        )
        g.add_conditional_edges(
            "retrieve",
            lambda s: "end" if "outcome" in s else "model",
            {"end": END, "model": "model"},
        )
        g.add_conditional_edges(
            "model",
            lambda s: "tools" if s.get("pending") else "guard_output",
            {"tools": "tools", "guard_output": "guard_output"},
        )
        g.add_edge("tools", "model")
        g.add_edge("guard_output", END)
        return g.compile()

    async def run(self, tenant_id: uuid.UUID, message: str, history: list[Message]) -> ChatResult:
        # tenant is request-scoped: build a per-call copy so state never leaks across requests
        scoped = LangGraphChatOrchestrator.__new__(LangGraphChatOrchestrator)
        scoped._provider, scoped._retriever, scoped._tools = (
            self._provider,
            self._retriever,
            self._tools,
        )
        scoped._tenant_id = tenant_id
        scoped._graph = scoped._build()
        out: _State = await scoped._graph.ainvoke(
            {
                "message": message,
                "history": history,
                "iterations": 0,
                "tool_ok": 0,
                "tools_used": [],
                "input_tokens": 0,
                "output_tokens": 0,
            }
        )
        citations = (
            [Citation(s.source_id, s.title, s.text[:200]) for s in out.get("sources", [])]
            if out["outcome"] == "answered"
            else []
        )
        return ChatResult(
            answer=out["answer"],
            outcome=out["outcome"],
            citations=citations,
            usage=Usage(out["input_tokens"], out["output_tokens"]),
            iterations=out["iterations"],
            tools_used=out["tools_used"],
        )

    async def _guard_input(self, s: _State) -> _State:
        # With deterministic tools registered, lookups of existing results must reach them;
        # the output guard still blocks model-made decisions. Without tools, refuse.
        if _DECISION_PATTERNS.search(s["message"]) and not self._tools.definitions():
            return {"outcome": "refused", "answer": REFUSAL_ANSWER}
        return {}

    async def _retrieve(self, s: _State) -> _State:
        assert self._tenant_id is not None
        prior = [h.content for h in s["history"] if h.role == "user"][-1:]
        query = " ".join([*prior, s["message"]])
        found = await self._retriever.retrieve(self._tenant_id, query)
        # defensive: only sources the retriever returned for this tenant call are used
        if not found and not self._tools.definitions():
            return {"outcome": "no_evidence", "answer": NO_EVIDENCE_ANSWER, "sources": []}
        # Without documents but with tools, the model may still answer from tool results.
        context = "\n".join(_wrap_source(x) for x in found)
        msgs = [
            Message("system", _PROMPT),
            *_history_as_data(s["history"]),
            Message("user", f"{context}\n\nPergunta: {s['message']}"),
        ]
        return {"sources": found, "messages": msgs}

    async def _model(self, s: _State) -> _State:
        resp = await complete_with_retry(
            self._provider, s["messages"], self._tools.definitions() or None
        )
        if resp.finish_reason in ("length", "error"):
            raise ChatError(f"model completion unsuccessful: {resp.finish_reason}")
        update: _State = {
            "input_tokens": s["input_tokens"] + resp.usage.input_tokens,
            "output_tokens": s["output_tokens"] + resp.usage.output_tokens,
            "pending": list(resp.tool_calls),
            "answer": resp.content,
        }
        if resp.tool_calls:
            if s["iterations"] >= MAX_TOOL_ITERATIONS:
                raise ChatError("tool iteration limit exceeded")
            update["messages"] = [
                *s["messages"],
                Message("assistant", resp.content, tool_calls=tuple(resp.tool_calls)),
            ]
        return update

    async def _run_tools(self, s: _State) -> _State:
        assert self._tenant_id is not None
        allowed = {d.name for d in self._tools.definitions()}
        msgs = list(s["messages"])
        ok = 0
        used = list(s["tools_used"])
        for call in s["pending"]:
            if call.name not in allowed:
                result = "ferramenta não permitida"
            else:
                args = {k: v for k, v in call.arguments.items() if k != "tenant_id"}
                try:
                    result = await self._tools.execute(self._tenant_id, call.name, args)
                    ok += 1
                    used.append(call.name)
                except Exception:  # noqa: BLE001 - never leak tool internals to the model
                    result = "erro ao executar a ferramenta"
            msgs.append(
                Message(
                    "tool", f"<resultado>{html.escape(result, quote=False)}</resultado>", call.id
                )
            )
        return {
            "messages": msgs,
            "pending": [],
            "iterations": s["iterations"] + 1,
            "tool_ok": s["tool_ok"] + ok,
            "tools_used": used,
        }

    async def _guard_output(self, s: _State) -> _State:
        answer = s["answer"]
        # Results the deterministic engine produced (a successful tool call) may be presented;
        # a claim with no successful tool result behind it is a model decision: rejected.
        if not answer.strip() or (s["tool_ok"] == 0 and _DECISION_CLAIM.search(answer)):
            raise ChatError("output rejected by guard")
        if not s.get("sources") and s["tool_ok"] == 0:
            return {"outcome": "no_evidence", "answer": NO_EVIDENCE_ANSWER}
        return {"outcome": "answered", "answer": answer}
