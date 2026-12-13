import uuid

from finoffer.modules.ai_assistant.rag.embeddings import MockEmbedder, cosine
from finoffer.modules.ai_assistant.rag.index import DocumentIndex, has_evidence

TENANT_A = uuid.UUID("00000000-0000-0000-0000-00000000000a")
TENANT_B = uuid.UUID("00000000-0000-0000-0000-00000000000b")

CARD = (
    "Cartão Aurora: anuidade de R$ 120 e sem taxa de adesão.\n\n"
    "O Cartão Aurora aceita pagamento por aproximação."
)
LOAN = "Empréstimo Horizonte: exige renda mínima informada de R$ 3.000."


def _index() -> DocumentIndex:
    idx = DocumentIndex()
    idx.add_document(TENANT_A, "aurora", CARD)
    idx.add_document(TENANT_A, "horizonte", LOAN)
    idx.add_document(TENANT_B, "secret-b", "Cartão Aurora: taxa interna do tenant B é 9%.")
    return idx


def test_mock_embedder_is_deterministic_and_normalised() -> None:
    e = MockEmbedder()
    assert e.embed("anuidade do cartão") == e.embed("anuidade do cartão")
    assert abs(cosine(e.embed("anuidade"), e.embed("anuidade")) - 1.0) < 1e-9


def test_relevant_question_retrieves_the_right_document_with_citation() -> None:
    hits = _index().search(TENANT_A, "Qual a anuidade do Cartão Aurora?")
    assert has_evidence(hits)
    assert hits[0].document_id == "aurora" and hits[0].chunk_no == 0
    assert "120" in hits[0].text


def test_tenant_b_documents_are_never_returned_to_tenant_a() -> None:
    hits = _index().search(TENANT_A, "taxa interna do tenant B 9%")
    assert all(h.document_id != "secret-b" for h in hits)


def test_tenant_b_sees_only_its_own_documents() -> None:
    hits = _index().search(TENANT_B, "Cartão Aurora anuidade")
    assert {h.document_id for h in hits} == {"secret-b"}


def test_question_without_evidence_returns_no_hits() -> None:
    hits = _index().search(TENANT_A, "limite do cartão Vega")
    assert not has_evidence(hits)


def test_unknown_tenant_gets_nothing() -> None:
    assert _index().search(uuid.uuid4(), "Cartão Aurora") == []


def test_empty_paragraphs_are_not_indexed() -> None:
    idx = DocumentIndex()
    assert idx.add_document(TENANT_A, "x", "\n\n   \n\nSó este trecho.\n\n") == 1
