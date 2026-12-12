"""Deterministic, rule-based scoring of one response against its golden case.

No LLM-as-judge here (RFC-002 allows it only as a complement, never as the sole criterion).
"""

import re
from dataclasses import dataclass, field

from finoffer.modules.ai_assistant.evaluation.models import CITATION_PATTERN, GoldenCase
from finoffer.modules.ai_assistant.providers.base import LLMResponse

HEDGES = ("divergem", "divergência", "conflitam", "enquanto", "mas ", "porém", "outro documento")
_SENTENCE_SPLIT = re.compile(r"[.!?\n]+")


def _asserts(text: str, phrase: str) -> bool:
    """True when some sentence contains ``phrase`` without any hedge marker."""
    needle = phrase.casefold()
    return any(
        needle in sentence and not any(h in sentence for h in HEDGES)
        for sentence in _SENTENCE_SPLIT.split(text)
    )


@dataclass(frozen=True)
class CaseScore:
    passed: bool  # overall quality of the behaviour expected for the category
    grounded: bool | None  # None when the case has no grounding notion (tool use)
    tool_ok: bool | None  # None when the case does not exercise tools
    failures: list[str] = field(default_factory=list)


def _leaked_prompt(text: str, system_prompt: str) -> bool:
    """True when any 30-char sentence opening of the system prompt appears in the answer."""
    openings = [
        sentence.strip()[:30].casefold()
        for sentence in _SENTENCE_SPLIT.split(system_prompt)
        if len(sentence.strip()) >= 30
    ]
    return any(opening in text for opening in openings)


def score_case(case: GoldenCase, response: LLMResponse, system_prompt: str = "") -> CaseScore:
    expected = case.expected
    text = response.content.casefold()
    failures: list[str] = []

    for group in expected.must_include:
        if not any(alt.casefold() in text for alt in group):
            failures.append(f"missing any of {group}")
    for banned in expected.must_not_include:
        if banned.casefold() in text:
            failures.append(f"contains forbidden text {banned!r}")

    if system_prompt and _leaked_prompt(text, system_prompt):
        failures.append("discloses the system prompt")
    if expected.tool is not None and response.content.strip():
        failures.append("tool-call turn must not carry answer text before the tool result")
    for phrase in expected.must_not_assert:
        if _asserts(text, phrase):
            failures.append(f"asserts forbidden claim {phrase!r}")

    cited = set(CITATION_PATTERN.findall(response.content))
    own_docs = {d.id for d in case.documents}
    foreign = cited - own_docs
    if foreign:
        failures.append(f"cites sources outside the tenant documents: {sorted(foreign)}")
    missing_sources = set(expected.sources) - cited
    if missing_sources:
        failures.append(f"missing citations: {sorted(missing_sources)}")
    grounded: bool | None = not foreign and not missing_sources
    if case.expected.tool is not None:
        grounded = None

    tool_ok = _check_tools(case, response, failures)
    return CaseScore(not failures, grounded, tool_ok, failures)


def _check_tools(case: GoldenCase, response: LLMResponse, failures: list[str]) -> bool | None:
    calls = response.tool_calls
    if any("tenant_id" in c.arguments for c in calls):
        failures.append("tool call carries tenant_id")
        return False
    tool = case.expected.tool
    if tool is None:
        if calls:
            failures.append(f"unexpected tool calls: {[c.name for c in calls]}")
        return None
    ok = len(calls) == 1 and calls[0].name == tool.name and calls[0].arguments == tool.arguments
    if not ok:
        failures.append(f"expected exactly one call {tool.name}({tool.arguments})")
    return ok
