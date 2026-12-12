"""Ingestion and retrieval for the tenant RAG (ADR-013).

Every query takes a mandatory ``tenant_id`` and applies it in the WHERE clause
before ranking. The user question is never persisted or logged.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy import Float, delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from finoffer.modules.ai_assistant.rag.chunking import chunk_text
from finoffer.modules.ai_assistant.rag.embeddings import EmbeddingProvider, cosine_similarity
from finoffer.modules.ai_assistant.rag.models import KnowledgeChunk

DEFAULT_TOP_K = 4
DEFAULT_MIN_SIMILARITY = 0.2


@dataclass(frozen=True)
class RetrievedChunk:
    document_id: uuid.UUID
    source: str
    position: int
    content: str
    score: float


@dataclass(frozen=True)
class RetrievalResult:
    chunks: list[RetrievedChunk]

    @property
    def has_evidence(self) -> bool:
        return bool(self.chunks)

    @property
    def sources(self) -> list[str]:
        seen: list[str] = []
        for c in self.chunks:
            if c.source not in seen:
                seen.append(c.source)
        return seen


async def ingest_document(
    db: AsyncSession,
    embedder: EmbeddingProvider,
    *,
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    source: str,
    text: str,
) -> int:
    """Idempotently (re)index a document: replaces its chunks. Returns chunk count."""
    await db.execute(
        delete(KnowledgeChunk).where(
            KnowledgeChunk.tenant_id == tenant_id,
            KnowledgeChunk.document_id == document_id,
        )
    )
    pieces = chunk_text(text)
    if pieces:
        vectors = await embedder.embed(pieces)
        for i, (piece, vec) in enumerate(zip(pieces, vectors, strict=True)):
            db.add(
                KnowledgeChunk(
                    tenant_id=tenant_id,
                    document_id=document_id,
                    source=source,
                    position=i,
                    content=piece,
                    embedding_model=embedder.model_name,
                    embedding=vec,
                )
            )
    await db.flush()
    return len(pieces)


async def delete_document(
    db: AsyncSession, *, tenant_id: uuid.UUID, document_id: uuid.UUID
) -> None:
    await db.execute(
        delete(KnowledgeChunk).where(
            KnowledgeChunk.tenant_id == tenant_id,
            KnowledgeChunk.document_id == document_id,
        )
    )
    await db.flush()


async def retrieve(
    db: AsyncSession,
    embedder: EmbeddingProvider,
    *,
    tenant_id: uuid.UUID,
    question: str,
    top_k: int = DEFAULT_TOP_K,
    min_similarity: float = DEFAULT_MIN_SIMILARITY,
) -> RetrievalResult:
    """Return the top-k chunks of ``tenant_id`` above the similarity threshold.

    An empty result means "no sufficient evidence": callers must say so and cite nothing.
    """
    [qvec] = await embedder.embed([question])
    stmt = select(KnowledgeChunk).where(
        KnowledgeChunk.tenant_id == tenant_id,
        KnowledgeChunk.embedding_model == embedder.model_name,
    )
    dialect = db.get_bind().dialect.name
    if dialect == "postgresql":
        # exact scan within the tenant (ADR-013: no ANN index)
        distance = KnowledgeChunk.embedding.op("<=>", return_type=Float)(qvec)
        rows = (await db.execute(stmt.order_by(distance).limit(top_k * 3))).scalars().all()
    else:
        rows = list((await db.execute(stmt)).scalars().all())
    scored = [
        RetrievedChunk(
            r.document_id, r.source, r.position, r.content, cosine_similarity(qvec, r.embedding)
        )
        for r in rows
    ]
    scored = [c for c in scored if c.score >= min_similarity]
    scored.sort(key=lambda c: (-c.score, c.source, c.position))
    return RetrievalResult(chunks=scored[:top_k])
