"""Unit tests for ELIG-01 — Eligibility engine + REST endpoint."""

import uuid
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient

from tests.conftest import OTHER_TENANT_ID, TEST_TENANT_ID

CUSTOMER_PAYLOAD = {
    "nome": "Maria Souza",
    "cpf_hash": "hashvalid123",
    "score_credito": 750,
    "renda_mensal": "5000.00",
    "segmento": "premium",
    "historico_produtos": [],
}

PRODUCT_PAYLOAD = {
    "nome": "Crédito Premium",
    "slug": "credito-premium",
    "tipo": "credito_pessoal",
    "eligibility_rules": {
        "score_minimo": 500,
        "renda_minima": 3000.0,
        "segmentos_permitidos": ["varejo", "premium"],
        "historico_excluido": [],
    },
}


async def _create_customer(client: AsyncClient, payload: dict | None = None) -> str:
    p = payload or CUSTOMER_PAYLOAD
    r = await client.post("/v1/customers", json=p)
    assert r.status_code == 201
    return r.json()["id"]


async def _create_product(client: AsyncClient, payload: dict | None = None) -> str:
    p = payload or PRODUCT_PAYLOAD
    r = await client.post("/v1/products", json=p)
    assert r.status_code == 201
    return r.json()["id"]


# ── Happy path ────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_eligible_all_criteria_pass(client: AsyncClient) -> None:
    cid = await _create_customer(client)
    pid = await _create_product(client)
    r = await client.post("/v1/eligibility/evaluate", json={"customer_id": cid, "product_id": pid})
    assert r.status_code == 200
    data = r.json()
    assert data["eligible"] is True
    assert len(data["criteria"]) == 4
    assert all(c["passed"] for c in data["criteria"])
    rules = {c["rule"] for c in data["criteria"]}
    assert rules == {"score_minimo", "renda_minima", "segmentos_permitidos", "historico_excluido"}


# ── Individual criterion failures ─────────────────────────────────────────────


@pytest.mark.asyncio
async def test_score_insuficiente(client: AsyncClient) -> None:
    cid = await _create_customer(client, {**CUSTOMER_PAYLOAD, "score_credito": 400})
    pid = await _create_product(client)
    r = await client.post("/v1/eligibility/evaluate", json={"customer_id": cid, "product_id": pid})
    assert r.status_code == 200
    data = r.json()
    assert data["eligible"] is False
    score_criterion = next(c for c in data["criteria"] if c["rule"] == "score_minimo")
    assert score_criterion["passed"] is False


@pytest.mark.asyncio
async def test_renda_insuficiente(client: AsyncClient) -> None:
    cid = await _create_customer(client, {**CUSTOMER_PAYLOAD, "renda_mensal": "1500.00"})
    pid = await _create_product(client)
    r = await client.post("/v1/eligibility/evaluate", json={"customer_id": cid, "product_id": pid})
    assert r.status_code == 200
    data = r.json()
    assert data["eligible"] is False
    renda_criterion = next(c for c in data["criteria"] if c["rule"] == "renda_minima")
    assert renda_criterion["passed"] is False


@pytest.mark.asyncio
async def test_segmento_nao_permitido(client: AsyncClient) -> None:
    cid = await _create_customer(client, {**CUSTOMER_PAYLOAD, "segmento": "pme"})
    pid = await _create_product(client)
    r = await client.post("/v1/eligibility/evaluate", json={"customer_id": cid, "product_id": pid})
    assert r.status_code == 200
    data = r.json()
    assert data["eligible"] is False
    seg_criterion = next(c for c in data["criteria"] if c["rule"] == "segmentos_permitidos")
    assert seg_criterion["passed"] is False


@pytest.mark.asyncio
async def test_historico_excluido(client: AsyncClient) -> None:
    excluded_id = str(uuid.uuid4())
    cid = await _create_customer(client, {**CUSTOMER_PAYLOAD, "historico_produtos": [excluded_id]})
    pid = await _create_product(
        client,
        {
            **PRODUCT_PAYLOAD,
            "slug": "prod-hist",
            "eligibility_rules": {
                **PRODUCT_PAYLOAD["eligibility_rules"],
                "historico_excluido": [excluded_id],
            },
        },
    )
    r = await client.post("/v1/eligibility/evaluate", json={"customer_id": cid, "product_id": pid})
    assert r.status_code == 200
    data = r.json()
    assert data["eligible"] is False
    hist_criterion = next(c for c in data["criteria"] if c["rule"] == "historico_excluido")
    assert hist_criterion["passed"] is False


# ── Edge cases ────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_todas_regras_none(client: AsyncClient) -> None:
    cid = await _create_customer(client, {**CUSTOMER_PAYLOAD, "segmento": "varejo"})
    pid = await _create_product(
        client,
        {**PRODUCT_PAYLOAD, "slug": "prod-none", "eligibility_rules": {}},
    )
    r = await client.post("/v1/eligibility/evaluate", json={"customer_id": cid, "product_id": pid})
    assert r.status_code == 200
    data = r.json()
    assert data["eligible"] is True
    assert all(c["passed"] for c in data["criteria"])


@pytest.mark.asyncio
async def test_score_exatamente_no_limite(client: AsyncClient) -> None:
    cid = await _create_customer(client, {**CUSTOMER_PAYLOAD, "score_credito": 500})
    pid = await _create_product(client)
    r = await client.post("/v1/eligibility/evaluate", json={"customer_id": cid, "product_id": pid})
    assert r.status_code == 200
    data = r.json()
    score_criterion = next(c for c in data["criteria"] if c["rule"] == "score_minimo")
    assert score_criterion["passed"] is True


@pytest.mark.asyncio
async def test_segmentos_lista_vazia_reprova(client: AsyncClient) -> None:
    cid = await _create_customer(client)
    pid = await _create_product(
        client,
        {
            **PRODUCT_PAYLOAD,
            "slug": "prod-seg-vazia",
            "eligibility_rules": {**PRODUCT_PAYLOAD["eligibility_rules"], "segmentos_permitidos": []},
        },
    )
    r = await client.post("/v1/eligibility/evaluate", json={"customer_id": cid, "product_id": pid})
    assert r.status_code == 200
    data = r.json()
    seg_criterion = next(c for c in data["criteria"] if c["rule"] == "segmentos_permitidos")
    assert seg_criterion["passed"] is False
    assert data["eligible"] is False


# ── Tenant isolation ──────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_customer_de_outro_tenant_retorna_404(client: AsyncClient) -> None:
    from finoffer.main import app
    from finoffer.database import get_db_session

    # client uses TEST_TENANT_ID; create customer under OTHER_TENANT_ID
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"X-Tenant-Id": str(OTHER_TENANT_ID)},
    ) as other_client:
        # override db to same session
        other_client.headers.update({"X-Tenant-Id": str(OTHER_TENANT_ID)})
        other_cid = await _create_customer(other_client)

    pid = await _create_product(client)
    r = await client.post(
        "/v1/eligibility/evaluate", json={"customer_id": other_cid, "product_id": pid}
    )
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_product_de_outro_tenant_retorna_404(client: AsyncClient) -> None:
    from finoffer.main import app

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"X-Tenant-Id": str(OTHER_TENANT_ID)},
    ) as other_client:
        other_pid = await _create_product(other_client)

    cid = await _create_customer(client)
    r = await client.post(
        "/v1/eligibility/evaluate", json={"customer_id": cid, "product_id": other_pid}
    )
    assert r.status_code == 404


# ── Auth & validation ─────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_sem_tenant_header_retorna_401() -> None:
    from finoffer.main import app

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as anon_client:
        r = await anon_client.post(
            "/v1/eligibility/evaluate",
            json={"customer_id": str(uuid.uuid4()), "product_id": str(uuid.uuid4())},
        )
    assert r.status_code == 401


@pytest.mark.asyncio
async def test_uuid_invalido_retorna_422(client: AsyncClient) -> None:
    r = await client.post(
        "/v1/eligibility/evaluate",
        json={"customer_id": "not-a-uuid", "product_id": str(uuid.uuid4())},
    )
    assert r.status_code == 422
