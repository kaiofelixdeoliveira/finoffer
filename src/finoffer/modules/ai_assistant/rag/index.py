"""Tenant-scoped retrieval index (FR-13). In-memory for AIA-04; pgvector store is pending ADR-014 setup."""

import uuid
from dataclasses import dataclass, field

from finoffer.modules.ai_assistant.rag.embeddings import MockEmbedder, cosine

MIN_SCORE = 0.3  # below this there is no usable evidence; lexical mock needs a higher bar than 0.2


@dataclass(frozen=True)
class Chunk:
    tenant_id: uuid.UUID
    document_id: str
    chunk_no: int
    text: str
    vector: tuple[float, ...] = field(repr=False)


@dataclass(frozen=True)
class Hit:
    document_id: str
    chunk_no: int
    text: str
    score: float


class DocumentIndex:
    def __init__(self, embedder: MockEmbedder | None = None) -> None:
        self._embedder = embedder or MockEmbedder()
        self._chunks: list[Chunk] = []

    def add_document(self, tenant_id: uuid.UUID, document_id: str, text: str) -> int:
        """Split on blank lines; each non-empty paragraph becomes a chunk. Returns chunk count."""
        paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
        for no, para in enumerate(paragraphs):
            vec = tuple(self._embedder.embed(para))
            self._chunks.append(Chunk(tenant_id, document_id, no, para, vec))
        return len(paragraphs)

    def search(self, tenant_id: uuid.UUID, query: str, k: int = 3) -> list[Hit]:
        """Only chunks of ``tenant_id`` are considered. Returns at most k hits above MIN_SCORE."""
        qv = self._embedder.embed(query)
        scored = [
            Hit(c.document_id, c.chunk_no, c.text, cosine(qv, list(c.vector)))
            for c in self._chunks
            if c.tenant_id == tenant_id
        ]
        scored = [h for h in scored if h.score >= MIN_SCORE]
        scored.sort(key=lambda h: (-h.score, h.document_id, h.chunk_no))
        return scored[:k]


def has_evidence(hits: list[Hit]) -> bool:
    return bool(hits)
