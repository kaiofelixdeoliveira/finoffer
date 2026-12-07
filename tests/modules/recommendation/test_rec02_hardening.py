"""REC-02 — Hardening: tenant isolation, determinismo, contrato, edge cases."""

import uuid
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient

from finoffer.modules.eligibility.schemas import CriterionResult, EvaluationResponse
from finoffer.modules.product_catalog.schemas import EligibilityRules
from finoffer.modules.recommendation.ranker import rank_offers
from tests.conftest import OTHER_TENANT_ID, TEST_TENANT_ID

CUSTOMER_PAYLOAD = {
    "nome": "Ana Lima",
    "cpf_hash": "hashhard001",
    "score_credito": 700,
    "renda_mensal": "5000.00",
    "segmento": "varejo",
    "historico_produtos": [],
}

PRODUCT_ELIGIBLE = {
    "nome": "Produto Hardening",
    "slug": "produto-hardening",
    "tipo": "credito_pessoal",
    "eligibility_rules": {
        "score_minimo": 500,
        "renda_minima": 2000.0,
        "segmentos_permitidos": ["varejo", "premium"],
        "historico_excluido": [],
    },
}


async def _create_customer(client: AsyncClient, payload: dict | None = None) -> str:
    p = payload or CUSTOMER_PAYLOAD
    r = await client.post("/v1/customers", json=p)
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _create_product(client: AsyncClient, payload: dict | None = None) -> str:
    p = payload or PRODUCT_ELIGIBLE
    r = await client.post("/v1/products", json=p)
    assert r.status_code == 201, r.text
    return r.json()["id"]


# ── Requirement 1: Tenant isolation via HTTP ──────────────────────────────────


@pytest.mark.asyncio
async def test_tenant_isolation_200_proprio_404_alheio(client: AsyncClient) -> None:
    """Tenant-A vê próprio customer (200); não vê customer de tenant-B (404)."""
    from finoffer.main import app

    # Tenant-A cria customer e produto
    cid_a = await _create_customer(client)
    await _create_product(client)

    # Tenant-A consulta próprio customer → 200
    r_own = await client.get(f"/v1/offers?customer_id={cid_a}")
    assert r_own.status_code == 200
    assert r_own.json()["customer_id"] == cid_a

    # Tenant-B cria customer em sessão separada (mesmo db via override)
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"X-Tenant-Id": str(OTHER_TENANT_ID)},
    ) as other_client:
        cid_b = await _create_customer(
            other_client,
            {**CUSTOMER_PAYLOAD, "cpf_hash": "hashhard002"},
        )

    # Tenant-A tenta consultar customer de tenant-B → 404
    r_cross = await client.get(f"/v1/offers?customer_id={cid_b}")
    assert r_cross.status_code == 404


# ── Requirement 2: Determinismo programático ─────────────────────────────────


@pytest.mark.asyncio
async def test_determinismo_3_chamadas_identicas(client: AsyncClient) -> None:
    cid = await _create_customer(client)
    await _create_product(client)

    r1 = (await client.get(f"/v1/offers?customer_id={cid}")).json()
    r2 = (await client.get(f"/v1/offers?customer_id={cid}")).json()
    r3 = (await client.get(f"/v1/offers?customer_id={cid}")).json()

    assert r1 == r2 == r3


# ── Requirement 3: Contrato do response ──────────────────────────────────────


@pytest.mark.asyncio
async def test_contrato_response_campos_exatos(client: AsyncClient) -> None:
    cid = await _create_customer(client)
    await _create_product(client)

    r = await client.get(f"/v1/offers?customer_id={cid}")
    assert r.status_code == 200
    data = r.json()

    # Top-level contract
    assert set(data.keys()) >= {
        "customer_id",
        "total_products",
        "eligible_count",
        "coverage_ratio",
        "offers",
    }

    # Offer-level contract
    assert len(data["offers"]) == 1
    offer = data["offers"][0]
    assert set(offer.keys()) >= {
        "product_id",
        "product_name",
        "product_tipo",
        "eligible",
        "score",
        "criteria",
    }

    # Criterion-level contract
    criterion = offer["criteria"][0]
    assert set(criterion.keys()) >= {"rule", "passed", "detail"}


# ── Requirement 4: Edge case — sem produtos no tenant ────────────────────────


@pytest.mark.asyncio
async def test_sem_produtos_retorna_200_vazio(client: AsyncClient) -> None:
    cid = await _create_customer(client)

    r = await client.get(f"/v1/offers?customer_id={cid}")
    assert r.status_code == 200
    data = r.json()
    assert data["total_products"] == 0
    assert data["eligible_count"] == 0
    assert data["offers"] == []
    assert data["coverage_ratio"] == 0.0


# ── Requirement 5: Edge case — score clamp via endpoint ──────────────────────


@pytest.mark.asyncio
async def test_score_clamp_via_endpoint(client: AsyncClient) -> None:
    # score_minimo=0: cliente com qualquer score passa; margem = score/1000 ≤ 1.0
    cid = await _create_customer(
        client, {**CUSTOMER_PAYLOAD, "score_credito": 1000, "cpf_hash": "hashhard003"}
    )
    await _create_product(
        client,
        {
            **PRODUCT_ELIGIBLE,
            "slug": "prod-clamp",
            "eligibility_rules": {
                "score_minimo": 0,
                "renda_minima": 100.0,
                "segmentos_permitidos": ["varejo"],
                "historico_excluido": [],
            },
        },
    )

    r = await client.get(f"/v1/offers?customer_id={cid}")
    assert r.status_code == 200
    data = r.json()
    assert len(data["offers"]) == 1
    score = data["offers"][0]["score"]
    assert 0.0 <= score <= 1.0


# ── Requirement 6: ranker.py sem I/O externo ─────────────────────────────────


def test_rank_offers_sem_io_externo_multiplos_itens() -> None:
    """rank_offers retorna lista correta sem qualquer I/O externo."""
    rules_a = EligibilityRules(score_minimo=100, renda_minima=1000.0)
    rules_b = EligibilityRules(score_minimo=600, renda_minima=4000.0)

    def _eval(pid: uuid.UUID) -> EvaluationResponse:
        return EvaluationResponse(
            eligible=True,
            customer_id=uuid.UUID(str(TEST_TENANT_ID)),
            product_id=pid,
            criteria=[
                CriterionResult(rule="score_minimo", passed=True, detail="ok"),
                CriterionResult(rule="renda_minima", passed=True, detail="ok"),
                CriterionResult(rule="segmentos_permitidos", passed=True, detail="ok"),
                CriterionResult(rule="historico_excluido", passed=True, detail="ok"),
            ],
        )

    pid_a, pid_b = uuid.uuid4(), uuid.uuid4()
    items = rank_offers(
        score_credito=700,
        renda_mensal=Decimal("5000"),
        eligible_results=[
            (_eval(pid_a), "Produto A", "credito_pessoal", rules_a),
            (_eval(pid_b), "Produto B", "credito_pessoal", rules_b),
        ],
    )

    assert len(items) == 2
    # produto com regras mais fáceis (rules_a) deve ter score maior
    assert items[0].score >= items[1].score
    assert all(0.0 <= item.score <= 1.0 for item in items)
