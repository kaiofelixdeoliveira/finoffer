"""Unit tests for OFF-01 — Eventos de impressão e clique em oferta."""

import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from finoffer.modules.offer_management.models import OfferEvent
from tests.conftest import OTHER_TENANT_ID, TEST_TENANT_ID

CUSTOMER_PAYLOAD = {
    "nome": "Carlos Pereira",
    "cpf_hash": "hashoff001",
    "score_credito": 700,
    "renda_mensal": "5000.00",
    "segmento": "varejo",
    "historico_produtos": [],
}

PRODUCT_PAYLOAD = {
    "nome": "Crédito Oferta",
    "slug": "credito-oferta",
    "tipo": "credito_pessoal",
    "eligibility_rules": {},
}


async def _create_customer(client: AsyncClient, payload: dict | None = None) -> str:
    r = await client.post("/v1/customers", json=payload or CUSTOMER_PAYLOAD)
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _create_product(client: AsyncClient, payload: dict | None = None) -> str:
    r = await client.post("/v1/products", json=payload or PRODUCT_PAYLOAD)
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _events(db: AsyncSession) -> list[OfferEvent]:
    result = await db.execute(select(OfferEvent))
    return list(result.scalars().all())


# ── Impressão ─────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_impressao_registrada_com_tenant_do_cabecalho(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    cid = await _create_customer(client)
    pid = await _create_product(client)

    r = await client.post(
        "/v1/interactions/impressions",
        json={"customer_id": cid, "product_id": pid, "position": 1},
    )
    assert r.status_code == 202
    assert r.json()["event_type"] == "offer_viewed"

    events = await _events(db_session)
    assert len(events) == 1
    assert events[0].event_type == "offer_viewed"
    assert events[0].tenant_id == TEST_TENANT_ID
    assert events[0].position == 1
    assert events[0].channel == "api"


# ── Clique ────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_clique_registrado(client: AsyncClient, db_session: AsyncSession) -> None:
    cid = await _create_customer(client)
    pid = await _create_product(client)
    rec_id = str(uuid.uuid4())

    r = await client.post(
        "/v1/interactions/clicks",
        json={
            "customer_id": cid,
            "product_id": pid,
            "recommendation_id": rec_id,
            "position": 2,
            "channel": "web",
        },
    )
    assert r.status_code == 202
    assert r.json()["event_type"] == "offer_clicked"

    events = await _events(db_session)
    assert len(events) == 1
    assert events[0].event_type == "offer_clicked"
    assert str(events[0].recommendation_id) == rec_id
    assert events[0].channel == "web"


# ── Tenant isolation na referência ────────────────────────────────────────────


@pytest.mark.asyncio
async def test_produto_de_outro_tenant_retorna_404_sem_gravar(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    from finoffer.main import app

    cid = await _create_customer(client)

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"X-Tenant-Id": str(OTHER_TENANT_ID)},
    ) as other_client:
        other_pid = await _create_product(other_client)

    r = await client.post(
        "/v1/interactions/impressions",
        json={"customer_id": cid, "product_id": other_pid, "position": 1},
    )
    assert r.status_code == 404
    assert await _events(db_session) == []


@pytest.mark.asyncio
async def test_cliente_de_outro_tenant_retorna_404_sem_gravar(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    from finoffer.main import app

    pid = await _create_product(client)

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"X-Tenant-Id": str(OTHER_TENANT_ID)},
    ) as other_client:
        other_cid = await _create_customer(other_client)

    r = await client.post(
        "/v1/interactions/clicks",
        json={"customer_id": other_cid, "product_id": pid, "position": 1},
    )
    assert r.status_code == 404
    assert await _events(db_session) == []


# ── Validação ─────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_posicao_zero_retorna_422(client: AsyncClient) -> None:
    cid = await _create_customer(client)
    pid = await _create_product(client)

    r = await client.post(
        "/v1/interactions/impressions",
        json={"customer_id": cid, "product_id": pid, "position": 0},
    )
    assert r.status_code == 422


@pytest.mark.asyncio
async def test_product_id_malformado_retorna_422(client: AsyncClient) -> None:
    cid = await _create_customer(client)

    r = await client.post(
        "/v1/interactions/clicks",
        json={"customer_id": cid, "product_id": "not-a-uuid", "position": 1},
    )
    assert r.status_code == 422


@pytest.mark.asyncio
async def test_sem_tenant_header_retorna_401() -> None:
    from finoffer.main import app

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as anon:
        r = await anon.post(
            "/v1/interactions/impressions",
            json={
                "customer_id": str(uuid.uuid4()),
                "product_id": str(uuid.uuid4()),
                "position": 1,
            },
        )
    assert r.status_code == 401
