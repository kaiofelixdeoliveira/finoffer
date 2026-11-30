"""
LLMProvider protocol — RFC-002 adapter interface.

Concrete implementations: AnthropicProvider, BedrockProvider (future).
Swap the provider via config without changing domain code.
"""

from typing import Any, Protocol, runtime_checkable

# TODO: define Message, ToolDefinition, LLMResponse types
# TODO: implement AnthropicProvider once RFC-002 is approved


@runtime_checkable
class LLMProvider(Protocol):
    async def complete(
        self, messages: list[Any], tools: list[Any] | None = None
    ) -> dict[str, Any]: ...
