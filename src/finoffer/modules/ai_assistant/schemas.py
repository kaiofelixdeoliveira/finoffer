import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Limitation = Literal["no_evidence", "eligibility_request", "financial_decision"]


class ChatRequest(BaseModel):
    # extra="forbid": a client-supplied tenant_id is rejected, never trusted (C-TENANT, RFC-006).
    model_config = ConfigDict(extra="forbid")

    session_id: uuid.UUID | None = None
    message: str = Field(min_length=1, max_length=2000)


class Citation(BaseModel):
    document_id: str
    chunk_no: int


class ChatResponse(BaseModel):
    session_id: uuid.UUID
    answer: str
    citations: list[Citation]
    limitations: list[Limitation]
    request_id: str
