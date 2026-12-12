"""Deterministic in-memory provider for tests and offline evaluation. Makes no network call."""

from collections.abc import Callable

from finoffer.modules.ai_assistant.providers.base import (
    LLMResponse,
    Message,
    ToolDefinition,
    Usage,
)

Responder = Callable[[list[Message], list[ToolDefinition] | None], LLMResponse]


class MockLLMProvider:
    """Replies with a scripted ``responder`` (or a fixed echo) and records every call."""

    def __init__(self, responder: Responder | None = None) -> None:
        self._responder = responder
        self.calls: list[list[Message]] = []

    async def complete(
        self, messages: list[Message], tools: list[ToolDefinition] | None = None
    ) -> LLMResponse:
        self.calls.append(list(messages))
        if self._responder is not None:
            return self._responder(messages, tools)
        last = messages[-1].content if messages else ""
        return LLMResponse(content=f"mock: {last}", usage=Usage(len(last), 6))
