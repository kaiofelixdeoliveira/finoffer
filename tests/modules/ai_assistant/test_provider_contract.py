import ast
import pathlib

import pytest

from finoffer.modules.ai_assistant.providers.base import (
    LLMProvider,
    LLMResponse,
    Message,
)
from finoffer.modules.ai_assistant.providers.errors import (
    LLMError,
    LLMRateLimitError,
    LLMUnavailableError,
)
from finoffer.modules.ai_assistant.providers.mock import MockLLMProvider
from finoffer.modules.ai_assistant.providers.retry import MAX_RETRIES, complete_with_retry

MSGS = [Message(role="user", content="oi")]


async def _no_sleep(_: float) -> None:
    return None


class _Flaky:
    def __init__(self, errors: list[Exception]) -> None:
        self.errors = errors
        self.calls = 0

    async def complete(self, messages: list[Message], tools: object = None) -> LLMResponse:
        self.calls += 1
        if self.errors:
            raise self.errors.pop(0)
        return LLMResponse(content="ok")


async def test_mock_is_a_deterministic_llm_provider() -> None:
    provider = MockLLMProvider()
    assert isinstance(provider, LLMProvider)
    assert (await provider.complete(MSGS)) == (await provider.complete(MSGS))
    assert (await provider.complete(MSGS)).content == "mock: oi"


def test_error_hierarchy_is_normalised() -> None:
    assert issubclass(LLMRateLimitError, LLMError)
    assert issubclass(LLMUnavailableError, LLMError)


async def test_transient_error_is_retried_then_succeeds() -> None:
    flaky = _Flaky([LLMRateLimitError(), LLMUnavailableError()])
    r = await complete_with_retry(flaky, MSGS, sleep=_no_sleep)  # type: ignore[arg-type]
    assert r.content == "ok" and flaky.calls == 3


async def test_retries_are_capped_at_two() -> None:
    flaky = _Flaky([LLMUnavailableError() for _ in range(5)])
    with pytest.raises(LLMUnavailableError):
        await complete_with_retry(flaky, MSGS, sleep=_no_sleep)  # type: ignore[arg-type]
    assert flaky.calls == MAX_RETRIES + 1 == 3


async def test_non_transient_error_is_not_retried() -> None:
    flaky = _Flaky([LLMError("bad request")])
    with pytest.raises(LLMError):
        await complete_with_retry(flaky, MSGS, sleep=_no_sleep)  # type: ignore[arg-type]
    assert flaky.calls == 1


async def test_backoff_grows_with_jitter() -> None:
    delays: list[float] = []

    async def record(s: float) -> None:
        delays.append(s)

    flaky = _Flaky([LLMRateLimitError(), LLMRateLimitError()])
    await complete_with_retry(
        flaky,  # type: ignore[arg-type]
        MSGS,
        base_delay=1.0,
        sleep=record,
        jitter=lambda: 0.5,
    )
    assert delays == [1.5, 3.0]


def test_domain_does_not_import_provider_sdks() -> None:
    root = pathlib.Path(__file__).parents[3] / "src/finoffer/modules/ai_assistant"
    banned = {"anthropic", "openai", "boto3", "botocore"}
    for path in root.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            names = (
                [a.name for a in node.names]
                if isinstance(node, ast.Import)
                else [node.module or ""]
                if isinstance(node, ast.ImportFrom)
                else []
            )
            assert not {n.split(".")[0] for n in names} & banned, path
