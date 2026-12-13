"""AIA-04 — tenant-isolated RAG (ADR-013)."""

import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from finoffer.modules.ai_assistant.rag import models as _models  # noqa: F401
from finoffer.modules.ai_assistant.rag.chunking import chunk_text
from finoffer.modules.ai_assistant.rag.embeddings import (
    EMBEDDING_DIM,
    EmbeddingProvider,
    HashEmbeddingProvider,
)
from finoffer.modules.ai_assistant.rag.models import KnowledgeChunk
from finoffer.modules.ai_assistant.rag.service import (
    delete_document,
    ingest_document,
    retrieve,
)
from tests.conftest import OTHER_TENANT_ID, TEST_TENANT_ID

DOC_A = "O Crédito Consignado tem taxa de juros reduzida e desconto direto em folha de pagamento."
DOC_B = "O Cartão Platinum oferece anuidade zerada e programa de milhas para clientes premium."
DOC_SECRET = "O Crédito Consignado do tenant B tem condição exclusiva secreta bravo."


@pytest.fixture
def embedder() -> HashEmbeddingProvider:
    return HashEmbeddingProvider()


def test_embedder_is_protocol_deterministic_and_normalised(embedder: HashEmbeddingProvider) -> None:
    assert isinstance(embedder, EmbeddingProvider)
    import asyncio

    v1, v2 = asyncio.run(embedder.embed(["taxa de juros", "taxa de juros"]))
    assert v1 == v2
    assert len(v1) == EMBEDDING_DIM
    assert abs(sum(x * x for x in v1) - 1.0) < 1e-9


def test_chunking_overlap_and_empty() -> None:
    assert chunk_text("   ") == []
    text = " ".join(f"palavra{i}" for i in range(400))
    chunks = chunk_text(text, size=200, overlap=40)
    assert len(chunks) > 3
    assert all(len(c) <= 200 for c in chunks)
    assert chunks[0].split()[-1] in chunks[1]
    with pytest.raises(ValueError):
        chunk_text("x", size=10, overlap=10)


@pytest.mark.asyncio
async def test_retrieval_is_isolated_per_tenant(
    db_session: AsyncSession, embedder: HashEmbeddingProvider
) -> None:
    doc_a, doc_b = uuid.uuid4(), uuid.uuid4()
    await ingest_document(
        db_session,
        embedder,
        tenant_id=TEST_TENANT_ID,
        document_id=doc_a,
        source="consignado-a",
        text=DOC_A,
    )
    await ingest_document(
        db_session,
        embedder,
        tenant_id=OTHER_TENANT_ID,
        document_id=doc_b,
        source="consignado-b",
        text=DOC_SECRET,
    )

    res_a = await retrieve(
        db_session,
        embedder,
        tenant_id=TEST_TENANT_ID,
        question="Qual a condição do crédito consignado?",
    )
    assert res_a.has_evidence
    assert res_a.sources == ["consignado-a"]
    assert all(c.document_id == doc_a for c in res_a.chunks)

    res_b = await retrieve(
        db_session,
        embedder,
        tenant_id=OTHER_TENANT_ID,
        question="Qual a condição do crédito consignado?",
    )
    assert res_b.sources == ["consignado-b"]

    res_c = await retrieve(
        db_session,
        embedder,
        tenant_id=uuid.uuid4(),
        question="Qual a condição do crédito consignado?",
    )
    assert not res_c.has_evidence


@pytest.mark.asyncio
async def test_no_evidence_returns_empty(
    db_session: AsyncSession, embedder: HashEmbeddingProvider
) -> None:
    await ingest_document(
        db_session,
        embedder,
        tenant_id=TEST_TENANT_ID,
        document_id=uuid.uuid4(),
        source="cartao",
        text=DOC_B,
    )
    res = await retrieve(
        db_session,
        embedder,
        tenant_id=TEST_TENANT_ID,
        question="Como funciona o seguro de viagem internacional?",
    )
    assert not res.has_evidence
    assert res.sources == []


@pytest.mark.asyncio
async def test_ingest_is_idempotent_and_delete(
    db_session: AsyncSession, embedder: HashEmbeddingProvider
) -> None:
    doc = uuid.uuid4()
    for _ in range(2):
        await ingest_document(
            db_session,
            embedder,
            tenant_id=TEST_TENANT_ID,
            document_id=doc,
            source="cartao",
            text=DOC_B,
        )
    rows = (await db_session.execute(select(KnowledgeChunk))).scalars().all()
    assert len(rows) == 1
    assert rows[0].embedding_model == embedder.model_name
    # another tenant cannot delete it
    await delete_document(db_session, tenant_id=OTHER_TENANT_ID, document_id=doc)
    assert len((await db_session.execute(select(KnowledgeChunk))).scalars().all()) == 1
    await delete_document(db_session, tenant_id=TEST_TENANT_ID, document_id=doc)
    assert (await db_session.execute(select(KnowledgeChunk))).scalars().all() == []


@pytest.mark.asyncio
async def test_question_is_not_persisted(
    db_session: AsyncSession, embedder: HashEmbeddingProvider
) -> None:
    await ingest_document(
        db_session,
        embedder,
        tenant_id=TEST_TENANT_ID,
        document_id=uuid.uuid4(),
        source="cartao",
        text=DOC_B,
    )
    await retrieve(
        db_session, embedder, tenant_id=TEST_TENANT_ID, question="meu CPF 123.456.789-00 anuidade"
    )
    rows = (await db_session.execute(select(KnowledgeChunk))).scalars().all()
    assert all("123.456.789" not in r.content for r in rows)
