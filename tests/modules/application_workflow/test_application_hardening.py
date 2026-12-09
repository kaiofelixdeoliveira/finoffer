"""APP-04 — Hardening: tenant isolation, full flow, transitions, and recommendation independence."""

import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker
from structlog.testing import capture_logs

from finoffer.modules.application_workflow.models import Application
from finoffer.modules.application_workflow.processor import ProcessOutcome
from finoffer.shared.outbox import OutboxEvent
from finoffer.shared.outbox_publisher import publish_pending
from finoffer.worker import process_message
from tests.conftest import OTHER_TENANT_ID, TEST_TENANT_ID

CUSTOMER_PAYLOAD = {
    "nome": "Helena Dias",
    "cpf_hash": "hashhard400",
    "score_credito": 700,
    "renda_mensal": "5000.00",
    "segmento": "varejo",
    "historico_produtos": [],
}
OPEN_PRODUCT = {
    "nome": "Crédito Livre",
    "slug": "credito-livre",
    "tipo": "credito_pessoal",
    "eligibility_rules": {},
}
RESTRICTED_PRODUCT = {
    "nome": "Crédito Exclusivo",
    "slug": "credito-exclusivo",
    "tipo": "credito_pessoal",
    "eligibility_rules": {"score_minimo": 900},
}
QUEUE = "https://sqs.example/queue"


class RecordingSqs:
    def __init__(self) -> None:
        self.bodies: list[str] = []

    def send_message(self, *, QueueUrl: str, MessageBody: str) -> object:  # noqa: N803
        self.bodies.append(MessageBody)
        return {}


def _tenant_client(tenant_id: uuid.UUID) -> AsyncClient:
    from finoffer.main import app

    return AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"X-Tenant-Id": str(tenant_id)},
    )


async def _request(client: AsyncClient, product: dict, cpf: str) -> tuple[str, str, str]:
    """Create customer, product and application. Returns (customer_id, product_id, application_id)."""
    cid = (await client.post("/v1/customers", json={**CUSTOMER_PAYLOAD, "cpf_hash": cpf})).json()[
        "id"
    ]
    pid = (await client.post("/v1/products", json=product)).json()["id"]
    created = await client.post("/v1/applications", json={"customer_id": cid, "product_id": pid})
    assert created.status_code == 202, created.text
    return cid, pid, created.json()["id"]


async def _run_pipeline(
    db: AsyncSession, factory: async_sessionmaker[AsyncSession]
) -> list[ProcessOutcome]:
    """Publish every pending outbox event to a fake SQS and feed each message to the worker."""
    await db.commit()
    sqs = RecordingSqs()
    await publish_pending(db, sqs, QUEUE, batch_size=50)
    await db.commit()
    return [await process_message({"Body": body}, factory) for body in sqs.bodies]


@pytest.fixture
def factory(db_engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(db_engine, expire_on_commit=False)


# ── Full flow ─────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_full_flow_pending_to_approved(
    client: AsyncClient, db_session: AsyncSession, factory: async_sessionmaker[AsyncSession]
) -> None:
    _, _, app_id = await _request(client, OPEN_PRODUCT, "hashflow01")
    assert (await client.get(f"/v1/applications/{app_id}")).json()["status"] == "PENDING"

    outcomes = await _run_pipeline(db_session, factory)

    assert outcomes == [ProcessOutcome.APPROVED]
    assert (await client.get(f"/v1/applications/{app_id}")).json()["status"] == "APPROVED"


@pytest.mark.asyncio
async def test_full_flow_pending_to_rejected(
    client: AsyncClient, db_session: AsyncSession, factory: async_sessionmaker[AsyncSession]
) -> None:
    _, _, app_id = await _request(client, RESTRICTED_PRODUCT, "hashflow02")

    outcomes = await _run_pipeline(db_session, factory)

    assert outcomes == [ProcessOutcome.REJECTED]
    assert (await client.get(f"/v1/applications/{app_id}")).json()["status"] == "REJECTED"


@pytest.mark.asyncio
async def test_published_event_is_marked_and_not_republished(
    client: AsyncClient, db_session: AsyncSession, factory: async_sessionmaker[AsyncSession]
) -> None:
    await _request(client, OPEN_PRODUCT, "hashflow03")
    await _run_pipeline(db_session, factory)

    events = list((await db_session.execute(select(OutboxEvent))).scalars().all())
    assert [e.status for e in events] == ["PUBLISHED"]
    assert await _run_pipeline(db_session, factory) == []


# ── Tenant isolation across API, publisher and worker ─────────────────────────


@pytest.mark.asyncio
async def test_tenant_isolation_end_to_end(
    client: AsyncClient, db_session: AsyncSession, factory: async_sessionmaker[AsyncSession]
) -> None:
    async with _tenant_client(OTHER_TENANT_ID) as other:
        _, _, a_id = await _request(client, OPEN_PRODUCT, "hashiso_a")
        _, _, b_id = await _request(other, RESTRICTED_PRODUCT, "hashiso_b")

        outcomes = await _run_pipeline(db_session, factory)

        assert sorted(o.value for o in outcomes) == ["APPROVED", "REJECTED"]
        assert (await client.get(f"/v1/applications/{a_id}")).json()["status"] == "APPROVED"
        assert (await other.get(f"/v1/applications/{b_id}")).json()["status"] == "REJECTED"
        assert (await client.get(f"/v1/applications/{b_id}")).status_code == 404
        assert (await other.get(f"/v1/applications/{a_id}")).status_code == 404


@pytest.mark.asyncio
async def test_each_published_message_carries_its_own_tenant(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    import json

    async with _tenant_client(OTHER_TENANT_ID) as other:
        await _request(client, OPEN_PRODUCT, "hashten_a")
        await _request(other, OPEN_PRODUCT, "hashten_b")
    await db_session.commit()

    sqs = RecordingSqs()
    await publish_pending(db_session, sqs, QUEUE, batch_size=50)

    assert {json.loads(b)["tenant_id"] for b in sqs.bodies} == {
        str(TEST_TENANT_ID),
        str(OTHER_TENANT_ID),
    }


# ── Invalid transitions ───────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_transition_out_of_a_final_state_is_rejected_and_logged(
    client: AsyncClient, db_session: AsyncSession, factory: async_sessionmaker[AsyncSession]
) -> None:
    _, _, app_id = await _request(client, OPEN_PRODUCT, "hashtrans01")
    await db_session.commit()
    sqs = RecordingSqs()
    await publish_pending(db_session, sqs, QUEUE, batch_size=50)
    await db_session.commit()
    message = {"Body": sqs.bodies[0]}
    assert await process_message(message, factory) == ProcessOutcome.APPROVED

    with capture_logs() as logs:
        outcome = await process_message(message, factory)

    assert outcome == ProcessOutcome.DUPLICATE
    rejected = [log for log in logs if log["event"] == "duplicate_message_discarded"]
    assert len(rejected) == 1
    assert rejected[0]["current_status"] == "APPROVED"
    assert rejected[0]["proposal_id"] == app_id
    status = await db_session.execute(
        select(Application.status)
        .where(Application.id == uuid.UUID(app_id))
        .execution_options(populate_existing=True)
    )
    assert status.scalar_one() == "APPROVED"


@pytest.mark.asyncio
async def test_rejected_application_cannot_be_reapproved_by_redelivery(
    client: AsyncClient, db_session: AsyncSession, factory: async_sessionmaker[AsyncSession]
) -> None:
    _, _, app_id = await _request(client, RESTRICTED_PRODUCT, "hashtrans02")
    await _run_pipeline(db_session, factory)
    # The product rules are relaxed afterwards; a redelivered message must not flip the result.
    from finoffer.modules.product_catalog.models import Product

    await db_session.execute(update(Product).values(eligibility_rules={}))
    await db_session.commit()
    sqs = RecordingSqs()
    event = (await db_session.execute(select(OutboxEvent))).scalar_one()
    from finoffer.shared.outbox_publisher import build_message_body

    sqs.bodies.append(build_message_body(event))

    outcome = await process_message({"Body": sqs.bodies[0]}, factory)

    assert outcome == ProcessOutcome.DUPLICATE
    assert (await client.get(f"/v1/applications/{app_id}")).json()["status"] == "REJECTED"


# ── Request-body tenant and recommendation independence ───────────────────────


@pytest.mark.asyncio
async def test_body_tenant_id_is_ignored(client: AsyncClient, db_session: AsyncSession) -> None:
    cid = (await client.post("/v1/customers", json=CUSTOMER_PAYLOAD)).json()["id"]
    pid = (await client.post("/v1/products", json=OPEN_PRODUCT)).json()["id"]

    r = await client.post(
        "/v1/applications",
        json={"customer_id": cid, "product_id": pid, "tenant_id": str(OTHER_TENANT_ID)},
    )
    assert r.status_code == 202

    application = (await db_session.execute(select(Application))).scalar_one()
    event = (await db_session.execute(select(OutboxEvent))).scalar_one()
    assert application.tenant_id == TEST_TENANT_ID
    assert event.tenant_id == TEST_TENANT_ID


@pytest.mark.asyncio
async def test_applications_do_not_change_recommendation(
    client: AsyncClient, db_session: AsyncSession, factory: async_sessionmaker[AsyncSession]
) -> None:
    cid = (await client.post("/v1/customers", json=CUSTOMER_PAYLOAD)).json()["id"]
    pid = (await client.post("/v1/products", json=OPEN_PRODUCT)).json()["id"]
    before = (await client.get(f"/v1/offers?customer_id={cid}")).json()

    created = await client.post("/v1/applications", json={"customer_id": cid, "product_id": pid})
    assert created.status_code == 202
    await _run_pipeline(db_session, factory)

    after = (await client.get(f"/v1/offers?customer_id={cid}")).json()
    assert before == after
