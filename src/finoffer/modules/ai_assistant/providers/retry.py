"""Retry policy (ADR-009): transient errors only, at most 2 retries, backoff with jitter."""

import asyncio
import random
from collections.abc import Awaitable, Callable

from finoffer.modules.ai_assistant.providers.base import (
    LLMProvider,
    LLMResponse,
    Message,
    ToolDefinition,
)
from finoffer.modules.ai_assistant.providers.errors import TRANSIENT_ERRORS

DEFAULT_MAX_RETRIES = 2  # ADR-009 default; callers may lower it for tight deadlines
MAX_RETRIES = DEFAULT_MAX_RETRIES


async def _sleep(seconds: float) -> None:
    await asyncio.sleep(seconds)


async def complete_with_retry(
    provider: LLMProvider,
    messages: list[Message],
    tools: list[ToolDefinition] | None = None,
    *,
    max_retries: int = DEFAULT_MAX_RETRIES,
    base_delay: float = 0.5,
    sleep: Callable[[float], Awaitable[None]] = _sleep,
    jitter: Callable[[], float] = random.random,
) -> LLMResponse:
    """Call the provider; retry only rate-limit/unavailable errors. No provider fallback."""
    attempt = 0
    while True:
        try:
            return await provider.complete(messages, tools)
        except TRANSIENT_ERRORS:
            if attempt >= max_retries:
                raise
            await sleep(base_delay * (2**attempt) * (1 + jitter()))
            attempt += 1
