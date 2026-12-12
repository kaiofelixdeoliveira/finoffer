"""
LLMProvider protocol — RFC-002 / ADR-009 adapter interface.

The only integration point between the assistant and any concrete provider.
No concrete provider (Anthropic, Bedrock, ...) exists until the evaluation ADR is
accepted; only ``MockLLMProvider`` implements this protocol today.
"""

from dataclasses import dataclass, field
from typing import Any, Literal, Protocol, runtime_checkable

Role = Literal["system", "user", "assistant", "tool"]
FinishReason = Literal["stop", "tool_use", "length", "error"]


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class Message:
    role: Role
    content: str
    tool_call_id: str | None = None  # set on role="tool" results
    tool_calls: tuple[ToolCall, ...] = ()  # set on role="assistant" turns that called tools


@dataclass(frozen=True)
class ToolDefinition:
    name: str
    description: str
    parameters: dict[str, Any]  # JSON schema, strict


@dataclass(frozen=True)
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0


@dataclass(frozen=True)
class LLMResponse:
    content: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    usage: Usage = field(default_factory=Usage)
    finish_reason: FinishReason = "stop"
    model: str = ""
    request_id: str = ""


@runtime_checkable
class LLMProvider(Protocol):
    async def complete(
        self, messages: list[Message], tools: list[ToolDefinition] | None = None
    ) -> LLMResponse: ...
