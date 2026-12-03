"""Unit tests for REC-01 — Recommendation engine + REST endpoint."""

import uuid
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient

from finoffer.modules.eligibility.schemas import CriterionResult, EvaluationResponse
from finoffer.modules.product_catalog.schemas import EligibilityRules
from finoffer.modules.recommendation.ranker import compute_score, rank_offers
from tests.conftest import OTHER_TENANT_ID

CUSTOMER_PAYLOAD = {
    "nome": "João Silva",
    "cpf_hash": "hashvalid999",
    "score_credito": 700,
    "renda_mensal": "5000.00",
    "segmento": "varejo",
    "historico_produtos": [],
}

PRODUCT_ELIGIBLE = {
    "nome": "Crédito Fácil",
    "slug": "credito-facil",
    "tipo": "credito_pessoal",
    "eligibility_rules": {
        "score_minimo": 500,
        "renda_minima": 3000.0,
        "segmentos_permitidos": ["varejo", "premium"],
        "historico_excluido": [],
    },
}

PRODUCT_INELIGIBLE = {
    "nome": "Crédito VIP",
    "slug": "credito-vip",
    "tipo": "credito_pessoal",
    "eligibility_rules": {
        "score_minimo": 900,
        "renda_minima": 3000.0,
        "segmentos_permitidos": ["premium"],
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


# ── Happy path ────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_happy_path_retorna_ofertas_elegiveis(client: AsyncClient) -> None:
    cid = await _create_customer(client)
    await _create_product(client, PRODUCT_ELIGIBLE)
    await _create_product(client, PRODUCT_INELIGIBLE)

    r = await client.get(f"/v1/offers?customer_id={cid}")
    assert r.status_code == 200
    data = r.json()
    assert data["total_products"] == 2
    assert data["eligible_count"] == 1
    assert len(data["offers"]) == 1
    assert data["offers"][0]["eligible"] is True


@pytest.mark.asyncio
async def test_response_contract(client: AsyncClient) -> None:
    cid = await _create_customer(client)
    await _create_product(client)

    r = await client.get(f"/v1/offers?customer_id={cid}")
    assert r.status_code == 200
    data = r.json()

    assert "customer_id" in data
    assert "total_products" in data
    assert "eligible_count" in data
    assert "coverage_ratio" in data
    assert "offers" in data

    offer = data["offers"][0]
    assert "product_id" in offer
    assert "product_name" in offer
    assert "product_tipo" in offer
    assert "eligible" in offer
    assert "score" in offer
    assert "criteria" in offer

    criterion = offer["criteria"][0]
    assert "rule" in criterion
    assert "passed" in criterion
    assert "detail" in criterion


@pytest.mark.asyncio
async def test_coverage_ratio_calculado_corretamente(client: AsyncClient) -> None:
    cid = await _create_customer(client)
    await _create_product(client, PRODUCT_ELIGIBLE)
    await _create_product(client, PRODUCT_INELIGIBLE)

    r = await client.get(f"/v1/offers?customer_id={cid}")
    data = r.json()
    assert data["coverage_ratio"] == pytest.approx(0.5)


# ── Ordering ──────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_ofertas_ordenadas_por_score_desc(client: AsyncClient) -> None:
    cid = await _create_customer(client)
    await _create_product(
        client,
        {
            **PRODUCT_ELIGIBLE,
            "slug": "prod-a",
            "eligibility_rules": {
                "score_minimo": 100,
                "renda_minima": 100.0,
                "segmentos_permitidos": ["varejo"],
                "historico_excluido": [],
            },
        },
    )
    await _create_product(
        client,
        {
            **PRODUCT_ELIGIBLE,
            "slug": "prod-b",
            "eligibility_rules": {
                "score_minimo": 600,
                "renda_minima": 4000.0,
                "segmentos_permitidos": ["varejo"],
                "historico_excluido": [],
            },
        },
    )

    r = await client.get(f"/v1/offers?customer_id={cid}")
    assert r.status_code == 200
    offers = r.json()["offers"]
    assert len(offers) == 2
    assert offers[0]["score"] >= offers[1]["score"]


# ── Edge cases ────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_sem_produtos_elegiveis(client: AsyncClient) -> None:
    cid = await _create_customer(client)
    await _create_product(client, PRODUCT_INELIGIBLE)

    r = await client.get(f"/v1/offers?customer_id={cid}")
    assert r.status_code == 200
    data = r.json()
    assert data["offers"] == []
    assert data["eligible_count"] == 0
    assert data["coverage_ratio"] == 0.0


@pytest.mark.asyncio
async def test_sem_produtos_no_tenant(client: AsyncClient) -> None:
    cid = await _create_customer(client)

    r = await client.get(f"/v1/offers?customer_id={cid}")
    assert r.status_code == 200
    data = r.json()
    assert data["total_products"] == 0
    assert data["offers"] == []
    assert data["eligible_count"] == 0
    assert data["coverage_ratio"] == 0.0


# ── Tenant isolation ──────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_customer_de_outro_tenant_retorna_404(client: AsyncClient) -> None:
    from finoffer.main import app

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"X-Tenant-Id": str(OTHER_TENANT_ID)},
    ) as other_client:
        other_cid = await _create_customer(other_client)

    r = await client.get(f"/v1/offers?customer_id={other_cid}")
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_sem_tenant_header_retorna_401() -> None:
    from finoffer.main import app

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as anon_client:
        r = await anon_client.get(f"/v1/offers?customer_id={uuid.uuid4()}")
    assert r.status_code == 401


# ── Determinism ───────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_determinismo_3_chamadas_identicas(client: AsyncClient) -> None:
    cid = await _create_customer(client)
    await _create_product(client)

    responses = [(await client.get(f"/v1/offers?customer_id={cid}")).json() for _ in range(3)]
    assert responses[0] == responses[1] == responses[2]


# ── Ranker unit tests ─────────────────────────────────────────────────────────


def _mock_evaluation(product_id: uuid.UUID) -> EvaluationResponse:
    return EvaluationResponse(
        eligible=True,
        customer_id=uuid.uuid4(),
        product_id=product_id,
        criteria=[
            CriterionResult(rule="score_minimo", passed=True, detail="ok"),
            CriterionResult(rule="renda_minima", passed=True, detail="ok"),
            CriterionResult(rule="segmentos_permitidos", passed=True, detail="ok"),
            CriterionResult(rule="historico_excluido", passed=True, detail="ok"),
        ],
    )


def test_compute_score_todas_regras_none() -> None:
    rules = EligibilityRules()
    score = compute_score(700, Decimal("5000"), rules)
    assert score == pytest.approx(1.0)


def test_compute_score_clamp_max() -> None:
    rules = EligibilityRules(score_minimo=0, renda_minima=100.0)
    score = compute_score(1000, Decimal("5000"), rules)
    assert 0.0 <= score <= 1.0


def test_compute_score_clamp_min() -> None:
    rules = EligibilityRules(score_minimo=1000, renda_minima=10000.0)
    score = compute_score(0, Decimal("100"), rules)
    assert score >= 0.0


def test_rank_offers_sem_elegiveis() -> None:
    result = rank_offers(700, Decimal("5000"), [])
    assert result == []


def test_rank_offers_sem_io_externo() -> None:
    pid = uuid.uuid4()
    rules = EligibilityRules(score_minimo=500)
    evaluation = _mock_evaluation(pid)
    items = rank_offers(700, Decimal("5000"), [(evaluation, "Prod A", "credito_pessoal", rules)])
    assert len(items) == 1
    assert items[0].product_id == pid
    assert 0.0 <= items[0].score <= 1.0
