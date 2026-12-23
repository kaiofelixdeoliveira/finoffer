from typing import Annotated

from fastapi import APIRouter, Depends

from finoffer.dependencies import DbSession, TenantId
from finoffer.modules.ai_assistant.providers.base import LLMProvider
from finoffer.modules.ai_assistant.providers.mock import MockLLMProvider
from finoffer.modules.ai_assistant.rag.index import DocumentIndex
from finoffer.modules.ai_assistant.schemas import ChatRequest, ChatResponse
from finoffer.modules.ai_assistant.service import answer
from finoffer.shared.request_context import current_request_id

router = APIRouter()

# Process-wide index and provider. Only the mock is wired: no concrete provider before ADR-013 (ADR-009).
_index = DocumentIndex()
_provider: LLMProvider = MockLLMProvider()


def get_index() -> DocumentIndex:
    return _index


def get_provider() -> LLMProvider:
    return _provider


@router.post("/chat", response_model=ChatResponse)
async def chat(
    body: ChatRequest,
    tenant_id: TenantId,
    index: Annotated[DocumentIndex, Depends(get_index)],
    provider: Annotated[LLMProvider, Depends(get_provider)],
    db: DbSession,
) -> ChatResponse:
    return await answer(
        provider, index, tenant_id, body.message, body.session_id, current_request_id() or "", db
    )
