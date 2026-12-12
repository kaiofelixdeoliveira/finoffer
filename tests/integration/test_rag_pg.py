"""AIA-04 — pgvector retrieval isolation on real PostgreSQL."""

import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from finoffer.modules.ai_assistant.rag.embeddings import HashEmbeddingProvider
from finoffer.modules.ai_assistant.rag.service import ingest_document, retrieve
from tests.integration.conftest import TENANT_A_ID, TENANT_B_ID


@pytest.mark.asyncio
async def test_pgvector_retrieval_isolated_by_tenant(pg_session: AsyncSession) -> None:
    emb = HashEmbeddingProvider()
    doc_a, doc_b = uuid.uuid4(), uuid.uuid4()
    await ingest_document(
        pg_session,
        emb,
        tenant_id=TENANT_A_ID,
        document_id=doc_a,
        source="a",
        text="Crédito consignado com desconto em folha de pagamento.",
    )
    await ingest_document(
        pg_session,
        emb,
        tenant_id=TENANT_B_ID,
        document_id=doc_b,
        source="b",
        text="Crédito consignado condição exclusiva secreta bravo.",
    )
    await pg_session.commit()
    res = await retrieve(
        pg_session, emb, tenant_id=TENANT_A_ID, question="crédito consignado condição"
    )
    assert res.has_evidence
    assert res.sources == ["a"]
    none = await retrieve(
        pg_session, emb, tenant_id=TENANT_A_ID, question="seguro viagem internacional"
    )
    assert not none.has_evidence
