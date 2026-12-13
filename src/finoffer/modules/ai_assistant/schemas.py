import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

MAX_HISTORY_CHARS = 8000


class HistoryItem(BaseModel):
    model_config = ConfigDict(extra="ignore")
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=2000)


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")  # tenant_id & co. in the body are ignored
    message: str = Field(min_length=1, max_length=2000)
    history: list[HistoryItem] = Field(default_factory=list, max_length=10)

    @model_validator(mode="after")
    def _bound_history(self) -> "ChatRequest":
        if sum(len(h.content) for h in self.history) > MAX_HISTORY_CHARS:
            raise ValueError("history too large")
        return self


class CitationOut(BaseModel):
    source_id: uuid.UUID
    title: str
    snippet: str


class ChatResponse(BaseModel):
    answer: str
    outcome: Literal["answered", "no_evidence", "refused"]
    citations: list[CitationOut]
    request_id: str | None
