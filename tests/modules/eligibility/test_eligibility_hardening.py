"""ELIG-02 — Hardening: HTTP tenant isolation, determinism, response contract, edge cases."""

import uuid
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient

from finoffer.modules.eligibility.rules import (
    evaluate_historico,
    evaluate_renda,
    evaluate_score,
    evaluate_segmento,
)
from finoffer.modules.eligibility.schemas import CriterionResult
from tests.conftest import OTHER_TENANT_ID

CUSTOMER_PAYLOAD: dict[str, object] = {
    "nome": "João Hardening",
    "cpf_hash": "hardeninghash01",
    "score_credito": 700,
    "renda_mensal": "4000.00",
    "segmento": "varejo",
    "historico_produtos": [],
}

PRODUCT_PAYLOAD: dict[str, object] = {
    "nome": "Produto Hardening",
    "slug": "produto-hardening",
    "tipo": "credito_pessoal",
    "eligibility_rules": {
        "score_minimo": 500,
        "renda_minima": 3000.0,
        "segmentos_permitidos": ["varejo", "premium"],
        "historico_excluido": [],
    },
}


async def _create_customer(client: AsyncClient, payload: dict[str, object] | None = None) -> str:
    p: dict[str, object] = payload or CUSTOMER_PAYLOAD
    r = await client.post("/v1/customers", json=p)
    assert r.status_code == 201
    result: str = r.json()["id"]
    return result


async def _create_product(client: AsyncClient, payload: dict[str, object] | None = None) -> str:
    p: dict[str, object] = payload or PRODUCT_PAYLOAD
    r = await client.post("/v1/products", json=p)
    assert r.status_code == 201
    result: str = r.json()["id"]
    return result


# ── Tenant isolation via HTTP completo ────────────────────────────────────────


@pytest.mark.asyncio
async def test_tenant_isolation_customer_404_e_proprio_tenant_200(
    client: AsyncClient,
) -> None:
    """Tenant-A vê 404 para customer de tenant-B; seu próprio customer retorna 200."""
    from finoffer.main import app

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"X-Tenant-Id": str(OTHER_TENANT_ID)},
    ) as other_client:
        other_cid = await _create_customer(
            other_client,
            {**CUSTOMER_PAYLOAD, "cpf_hash": "other-tenant-cust"},
        )

    pid = await _create_product(client)

    # tenant-A tenta acessar customer de tenant-B → 404
    r = await client.post(
        "/v1/eligibility/evaluate",
        json={"customer_id": other_cid, "product_id": pid},
    )
    assert r.status_code == 404

    # tenant-A avaliando seu próprio customer → 200
    cid = await _create_customer(client)
    r2 = await client.post(
        "/v1/eligibility/evaluate",
        json={"customer_id": cid, "product_id": pid},
    )
    assert r2.status_code == 200


@pytest.mark.asyncio
async def test_tenant_isolation_product_404_e_proprio_tenant_200(
    client: AsyncClient,
) -> None:
    """Tenant-A vê 404 para product de tenant-B; seu próprio product retorna 200."""
    from finoffer.main import app

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"X-Tenant-Id": str(OTHER_TENANT_ID)},
    ) as other_client:
        other_pid = await _create_product(
            other_client,
            {**PRODUCT_PAYLOAD, "slug": "other-tenant-prod"},
        )

    cid = await _create_customer(client)

    # tenant-A tenta acessar product de tenant-B → 404
    r = await client.post(
        "/v1/eligibility/evaluate",
        json={"customer_id": cid, "product_id": other_pid},
    )
    assert r.status_code == 404

    # tenant-A avaliando seu próprio product → 200
    pid = await _create_product(client)
    r2 = await client.post(
        "/v1/eligibility/evaluate",
        json={"customer_id": cid, "product_id": pid},
    )
    assert r2.status_code == 200


# ── Determinismo ──────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_determinismo_3_chamadas_identicas(client: AsyncClient) -> None:
    """Mesmo input → 3 responses byte-idênticos."""
    cid = await _create_customer(client)
    pid = await _create_product(client)
    payload = {"customer_id": cid, "product_id": pid}

    r1 = await client.post("/v1/eligibility/evaluate", json=payload)
    r2 = await client.post("/v1/eligibility/evaluate", json=payload)
    r3 = await client.post("/v1/eligibility/evaluate", json=payload)

    assert r1.status_code == r2.status_code == r3.status_code == 200
    assert r1.json() == r2.json() == r3.json()


# ── Contrato do response ──────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_contrato_response_campos_e_tipos(client: AsyncClient) -> None:
    """Response contém exatamente os campos esperados com os tipos corretos."""
    cid = await _create_customer(client)
    pid = await _create_product(client)
    r = await client.post("/v1/eligibility/evaluate", json={"customer_id": cid, "product_id": pid})
    assert r.status_code == 200
    data = r.json()

    # campos de topo
    assert set(data.keys()) == {"eligible", "customer_id", "product_id", "criteria"}
    assert isinstance(data["eligible"], bool)
    assert uuid.UUID(data["customer_id"])  # válido como UUID
    assert uuid.UUID(data["product_id"])

    # criteria: exatamente 4 itens
    assert len(data["criteria"]) == 4
    expected_rules = {"score_minimo", "renda_minima", "segmentos_permitidos", "historico_excluido"}
    assert {c["rule"] for c in data["criteria"]} == expected_rules

    for criterion in data["criteria"]:
        assert set(criterion.keys()) == {"rule", "passed", "detail"}
        assert isinstance(criterion["rule"], str)
        assert isinstance(criterion["passed"], bool)
        assert isinstance(criterion["detail"], str)


# ── Edge cases ────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_historico_excluido_lista_vazia_passa(client: AsyncClient) -> None:
    """`historico_excluido: []` explícito (≠ None) com histórico vazio → passed: true."""
    cid = await _create_customer(client)
    base_rules: dict[str, object] = {
        "score_minimo": 500,
        "renda_minima": 3000.0,
        "segmentos_permitidos": ["varejo", "premium"],
        "historico_excluido": [],
    }
    pid = await _create_product(
        client,
        {
            **PRODUCT_PAYLOAD,
            "slug": "prod-hist-vazia",
            "eligibility_rules": base_rules,
        },
    )
    r = await client.post("/v1/eligibility/evaluate", json={"customer_id": cid, "product_id": pid})
    assert r.status_code == 200
    data = r.json()
    hist_criterion = next(c for c in data["criteria"] if c["rule"] == "historico_excluido")
    assert hist_criterion["passed"] is True


# ── rules.py sem I/O externo ──────────────────────────────────────────────────


def test_rules_sem_io_evaluate_score() -> None:
    result = evaluate_score(600, 500)
    assert isinstance(result, CriterionResult)
    assert result.rule == "score_minimo"
    assert result.passed is True


def test_rules_sem_io_evaluate_renda() -> None:
    result = evaluate_renda(Decimal("4000.00"), 3000.0)
    assert isinstance(result, CriterionResult)
    assert result.rule == "renda_minima"
    assert result.passed is True


def test_rules_sem_io_evaluate_segmento() -> None:
    result = evaluate_segmento("varejo", ["varejo", "premium"])
    assert isinstance(result, CriterionResult)
    assert result.rule == "segmentos_permitidos"
    assert result.passed is True


def test_rules_sem_io_evaluate_historico() -> None:
    result = evaluate_historico([], None)
    assert isinstance(result, CriterionResult)
    assert result.rule == "historico_excluido"
    assert result.passed is True
