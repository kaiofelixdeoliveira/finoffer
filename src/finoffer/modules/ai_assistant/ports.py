"""Ports for the chat graph (ADR-014). AIA-04 (RAG) and AIA-05 (tools) plug in here."""

import uuid
from dataclasses import dataclass
from typing import Any, Protocol

from finoffer.modules.ai_assistant.providers.base import ToolDefinition


@dataclass(frozen=True)
class Source:
    source_id: uuid.UUID
    title: str
    text: str


class Retriever(Protocol):
    async def retrieve(self, tenant_id: uuid.UUID, query: str) -> list[Source]: ...


class ToolRegistry(Protocol):
    def definitions(self) -> list[ToolDefinition]: ...

    async def execute(self, tenant_id: uuid.UUID, name: str, arguments: dict[str, Any]) -> str: ...


class NullRetriever:
    async def retrieve(self, tenant_id: uuid.UUID, query: str) -> list[Source]:
        return []


class EmptyToolRegistry:
    def definitions(self) -> list[ToolDefinition]:
        return []

    async def execute(self, tenant_id: uuid.UUID, name: str, arguments: dict[str, Any]) -> str:
        raise KeyError(name)
