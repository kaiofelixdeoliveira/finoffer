"""OFF-02 — Hardening: tenant isolation, validation, and independence from recommendation."""

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from finoffer.modules.offer_management.models import OfferEvent
from tests.conftest import OTHER_TENANT_ID, TEST_TENANT_ID

CUSTOMER_PAYLOAD = {
    "nome": "Beatriz Nunes",
    "cpf_hash": "hashhard201",
    "score_credito": 700,
    "renda_mensal": "5000.00",
    "segmento": "varejo",
    "historico_produtos": [],
}

PRODUCT_PAYLOAD = {
    "nome": "Crédito Hardening",
    "slug": "credito-hardening",
    "tipo": "credito_pessoal",
    "eligibility_rules": {"score_minimo": 500},
}


async def _create_customer(client: AsyncClient, payload: dict | None = None) -> str:
    r = await client.post("/v1/customers", json=payload or CUSTOMER_PAYLOAD)
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _create_product(client: AsyncClient, payload: dict | None = None) -> str:
    r = await client.post("/v1/products", json=payload or PRODUCT_PAYLOAD)
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _event_count(db: AsyncSession) -> int:
    result = await db.execute(select(func.count()).select_from(OfferEvent))
    return int(result.scalar_one())


# ── Requirement 1: body tenant_id is ignored ───────────────────────────────


@pytest.mark.asyncio
async def test_body_tenant_id_is_ignored(client: AsyncClient, db_session: AsyncSession) -> None:
    cid = await _create_customer(client)
    pid = await _create_product(client)

    r = await client.post(
        "/v1/interactions/impressions",
        json={
            "customer_id": cid,
            "product_id": pid,
            "position": 1,
            "tenant_id": str(OTHER_TENANT_ID),
        },
    )
    assert r.status_code == 202

    result = await db_session.execute(select(OfferEvent))
    events = list(result.scalars().all())
    assert len(events) == 1
    assert events[0].tenant_id == TEST_TENANT_ID


# ── Requirement 2: cross-tenant does not record ──────────────────────────────────


@pytest.mark.asyncio
async def test_cross_tenant_click_is_not_recorded(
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

    before = await _event_count(db_session)
    r = await client.post(
        "/v1/interactions/clicks",
        json={"customer_id": other_cid, "product_id": pid, "position": 1},
    )
    assert r.status_code == 404
    assert await _event_count(db_session) == before


# ── Requirement 3: negative or zero position ───────────────────────────────────


@pytest.mark.asyncio
async def test_negative_position_returns_422(client: AsyncClient, db_session: AsyncSession) -> None:
    cid = await _create_customer(client)
    pid = await _create_product(client)

    r = await client.post(
        "/v1/interactions/clicks",
        json={"customer_id": cid, "product_id": pid, "position": -3},
    )
    assert r.status_code == 422
    assert await _event_count(db_session) == 0


# ── Requirement 4: malformed UUID ────────────────────────────────────────────


@pytest.mark.asyncio
async def test_malformed_customer_id_returns_422(client: AsyncClient) -> None:
    pid = await _create_product(client)

    r = await client.post(
        "/v1/interactions/impressions",
        json={"customer_id": "abc", "product_id": pid, "position": 1},
    )
    assert r.status_code == 422


# ── Requirement 5: default channel ───────────────────────────────────────────────


@pytest.mark.asyncio
async def test_default_channel_is_api(client: AsyncClient, db_session: AsyncSession) -> None:
    cid = await _create_customer(client)
    pid = await _create_product(client)

    r = await client.post(
        "/v1/interactions/impressions",
        json={"customer_id": cid, "product_id": pid, "position": 1},
    )
    assert r.status_code == 202

    result = await db_session.execute(select(OfferEvent))
    assert result.scalar_one().channel == "api"


# ── Requirement 6: no effect on recommendation ──────────────────────────────


@pytest.mark.asyncio
async def test_events_do_not_change_recommendation(client: AsyncClient) -> None:
    cid = await _create_customer(client)
    pid = await _create_product(client)

    before = (await client.get(f"/v1/offers?customer_id={cid}")).json()

    impression = await client.post(
        "/v1/interactions/impressions",
        json={"customer_id": cid, "product_id": pid, "position": 1},
    )
    assert impression.status_code == 202

    click = await client.post(
        "/v1/interactions/clicks",
        json={"customer_id": cid, "product_id": pid, "position": 1},
    )
    assert click.status_code == 202

    after = (await client.get(f"/v1/offers?customer_id={cid}")).json()
    assert before == after
