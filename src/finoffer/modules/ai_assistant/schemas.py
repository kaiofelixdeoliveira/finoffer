import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class HistoryItem(BaseModel):
    model_config = ConfigDict(extra="ignore")
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=2000)


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")  # tenant_id & co. in the body are ignored
    message: str = Field(min_length=1, max_length=2000)
    history: list[HistoryItem] = Field(default_factory=list, max_length=10)


class CitationOut(BaseModel):
    source_id: uuid.UUID
    title: str
    snippet: str


class ChatResponse(BaseModel):
    answer: str
    outcome: Literal["answered", "no_evidence", "refused"]
    citations: list[CitationOut]
    request_id: str | None
