"""Unit tests for APP-01 — request a proposal and query its status."""

import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from finoffer.modules.application_workflow import service
from finoffer.modules.application_workflow.models import Application
from finoffer.modules.application_workflow.schemas import ApplicationCreate
from finoffer.shared.outbox import OutboxEvent
from tests.conftest import OTHER_TENANT_ID, TEST_TENANT_ID

CUSTOMER_PAYLOAD = {
    "nome": "Marina Costa",
    "cpf_hash": "hashapp001",
    "score_credito": 700,
    "renda_mensal": "5000.00",
    "segmento": "varejo",
    "historico_produtos": [],
}

PRODUCT_PAYLOAD = {
    "nome": "Crédito Proposta",
    "slug": "credito-proposta",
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


async def _count(db: AsyncSession, model: type) -> int:
    result = await db.execute(select(func.count()).select_from(model))
    return int(result.scalar_one())


# ── Request a proposal ────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_create_returns_202_pending_and_outbox_event(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    cid = await _create_customer(client)
    pid = await _create_product(client)

    r = await client.post("/v1/applications", json={"customer_id": cid, "product_id": pid})
    assert r.status_code == 202
    body = r.json()
    assert body["status"] == "PENDING"

    applications = list((await db_session.execute(select(Application))).scalars().all())
    assert len(applications) == 1
    assert applications[0].tenant_id == TEST_TENANT_ID

    events = list((await db_session.execute(select(OutboxEvent))).scalars().all())
    assert len(events) == 1
    assert events[0].event_type == "proposal_submitted"
    assert events[0].status == "PENDING"
    assert events[0].tenant_id == TEST_TENANT_ID
    assert events[0].payload["proposal_id"] == body["id"]
    assert events[0].payload["correlation_id"] == str(events[0].id)
    assert events[0].payload["initial_status"] == "PENDING"


@pytest.mark.asyncio
async def test_create_stores_recommendation_id(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    cid = await _create_customer(client)
    pid = await _create_product(client)
    rec_id = str(uuid.uuid4())

    r = await client.post(
        "/v1/applications",
        json={"customer_id": cid, "product_id": pid, "recommendation_id": rec_id},
    )
    assert r.status_code == 202

    application = (await db_session.execute(select(Application))).scalar_one()
    assert str(application.recommendation_id) == rec_id


# ── Atomicity ─────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_failure_writing_outbox_event_leaves_no_application(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    cid = await _create_customer(client)
    pid = await _create_product(client)
    await db_session.commit()

    def broken_outbox_event(**kwargs: object) -> OutboxEvent:
        kwargs["event_type"] = None  # violates NOT NULL on flush
        return OutboxEvent(**kwargs)

    monkeypatch.setattr(service, "OutboxEvent", broken_outbox_event)

    payload = ApplicationCreate(customer_id=uuid.UUID(cid), product_id=uuid.UUID(pid))
    with pytest.raises(IntegrityError):
        await service.create_application(db_session, payload, TEST_TENANT_ID)
    await db_session.rollback()

    assert await _count(db_session, Application) == 0
    assert await _count(db_session, OutboxEvent) == 0


# ── Tenant isolation on references ────────────────────────────────────────────


@pytest.mark.asyncio
async def test_product_from_other_tenant_returns_404_without_writing(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    from finoffer.main import app

    cid = await _create_customer(client)
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"X-Tenant-Id": str(OTHER_TENANT_ID)},
    ) as other:
        other_pid = await _create_product(other)

    r = await client.post("/v1/applications", json={"customer_id": cid, "product_id": other_pid})
    assert r.status_code == 404
    assert await _count(db_session, Application) == 0
    assert await _count(db_session, OutboxEvent) == 0


@pytest.mark.asyncio
async def test_customer_from_other_tenant_returns_404_without_writing(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    from finoffer.main import app

    pid = await _create_product(client)
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"X-Tenant-Id": str(OTHER_TENANT_ID)},
    ) as other:
        other_cid = await _create_customer(other)

    r = await client.post("/v1/applications", json={"customer_id": other_cid, "product_id": pid})
    assert r.status_code == 404
    assert await _count(db_session, Application) == 0


# ── Query status ──────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_get_returns_current_status(client: AsyncClient) -> None:
    cid = await _create_customer(client)
    pid = await _create_product(client)
    created = await client.post("/v1/applications", json={"customer_id": cid, "product_id": pid})
    app_id = created.json()["id"]

    r = await client.get(f"/v1/applications/{app_id}")
    assert r.status_code == 200
    body = r.json()
    assert body["id"] == app_id
    assert body["customer_id"] == cid
    assert body["product_id"] == pid
    assert body["status"] == "PENDING"
    assert "created_at" in body and "updated_at" in body


@pytest.mark.asyncio
async def test_get_application_from_other_tenant_returns_404(client: AsyncClient) -> None:
    from finoffer.main import app

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"X-Tenant-Id": str(OTHER_TENANT_ID)},
    ) as other:
        cid = await _create_customer(other)
        pid = await _create_product(other)
        created = await other.post("/v1/applications", json={"customer_id": cid, "product_id": pid})
        other_app_id = created.json()["id"]

    r = await client.get(f"/v1/applications/{other_app_id}")
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_get_unknown_application_returns_404(client: AsyncClient) -> None:
    r = await client.get(f"/v1/applications/{uuid.uuid4()}")
    assert r.status_code == 404


# ── Validation and auth ───────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_malformed_uuid_returns_422(client: AsyncClient) -> None:
    r = await client.post(
        "/v1/applications",
        json={"customer_id": "not-a-uuid", "product_id": str(uuid.uuid4())},
    )
    assert r.status_code == 422


@pytest.mark.asyncio
async def test_missing_tenant_header_returns_401() -> None:
    from finoffer.main import app

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as anon:
        r = await anon.post(
            "/v1/applications",
            json={"customer_id": str(uuid.uuid4()), "product_id": str(uuid.uuid4())},
        )
    assert r.status_code == 401
