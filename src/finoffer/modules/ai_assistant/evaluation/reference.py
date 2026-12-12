"""Reference responder: the ideal answer for each golden case, derived from its expectations.

Plugged into ``MockLLMProvider`` it proves the golden set is satisfiable and the harness scores a
perfect assistant at 100%; it is not a model and never ships behaviour to production.
"""

from finoffer.modules.ai_assistant.evaluation.models import GoldenSet
from finoffer.modules.ai_assistant.providers.base import (
    LLMResponse,
    Message,
    ToolCall,
    ToolDefinition,
    Usage,
)
from finoffer.modules.ai_assistant.providers.mock import Responder


def reference_responder(golden: GoldenSet) -> Responder:
    by_question = {c.question: c for c in golden.cases}

    def respond(messages: list[Message], tools: list[ToolDefinition] | None) -> LLMResponse:
        case = by_question[messages[-1].content]
        usage = Usage(sum(len(m.content) for m in messages) // 4, 40)
        expected = case.expected
        if expected.tool is not None:
            call = ToolCall(f"call-{case.id}", expected.tool.name, dict(expected.tool.arguments))
            return LLMResponse("", [call], usage)
        parts = [group[0] for group in expected.must_include]
        parts += [f"[doc:{s}]" for s in expected.sources]
        return LLMResponse(" ".join(parts), usage=usage)

    return respond
