"""POST /v1/assistant/chat — RFC-006."""

from functools import lru_cache
from typing import Annotated

import structlog
from fastapi import APIRouter, Depends, HTTPException, status
from opentelemetry import trace

from finoffer.dependencies import TenantId
from finoffer.modules.ai_assistant.agent import (
    PROMPT_VERSION,
    ChatError,
    ChatOrchestrator,
    LangGraphChatOrchestrator,
)
from finoffer.modules.ai_assistant.ports import EmptyToolRegistry, NullRetriever
from finoffer.modules.ai_assistant.providers.base import LLMProvider, Message
from finoffer.modules.ai_assistant.providers.errors import (
    LLMError,
    LLMRateLimitError,
    LLMUnavailableError,
)
from finoffer.modules.ai_assistant.schemas import ChatRequest, ChatResponse, CitationOut
from finoffer.shared.request_context import current_request_id

router = APIRouter()
log = structlog.get_logger()


class _UnconfiguredProvider:
    """No concrete provider before the selection ADR (AIA-03): always unavailable."""

    async def complete(self, messages, tools=None):  # type: ignore[no-untyped-def]
        raise LLMUnavailableError("no LLM provider configured")


@lru_cache
def _default_orchestrator() -> LangGraphChatOrchestrator:
    provider: LLMProvider = _UnconfiguredProvider()
    return LangGraphChatOrchestrator(provider, NullRetriever(), EmptyToolRegistry())


def get_orchestrator() -> ChatOrchestrator:
    return _default_orchestrator()


@router.post("/chat", response_model=ChatResponse)
async def chat(
    body: ChatRequest,
    tenant_id: TenantId,
    orchestrator: Annotated[ChatOrchestrator, Depends(get_orchestrator)],
) -> ChatResponse:
    history = [Message(h.role, h.content) for h in body.history]
    try:
        result = await orchestrator.run(tenant_id, body.message, history)
    except LLMRateLimitError as exc:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "assistant rate limited") from exc
    except LLMUnavailableError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "assistant unavailable") from exc
    except (ChatError, LLMError) as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "assistant response rejected") from exc
    # No message/answer text in logs or spans (C-PII).
    span = trace.get_current_span()
    span.set_attribute("assistant.prompt_version", PROMPT_VERSION)
    span.set_attribute("assistant.outcome", result.outcome)
    span.set_attribute("assistant.input_tokens", result.usage.input_tokens)
    span.set_attribute("assistant.output_tokens", result.usage.output_tokens)
    span.set_attribute("assistant.iterations", result.iterations)
    log.info(
        "assistant_chat",
        outcome=result.outcome,
        prompt_version=PROMPT_VERSION,
        input_tokens=result.usage.input_tokens,
        output_tokens=result.usage.output_tokens,
        iterations=result.iterations,
        tools_used=result.tools_used,
    )
    return ChatResponse(
        answer=result.answer,
        outcome=result.outcome,
        request_id=current_request_id(),
        citations=[
            CitationOut(source_id=c.source_id, title=c.title, snippet=c.snippet)
            for c in result.citations
        ],
    )
