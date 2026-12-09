"""Unit tests for APP-03 — worker processes proposals."""

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from finoffer.modules.application_workflow import processor
from finoffer.modules.application_workflow.models import Application
from finoffer.modules.application_workflow.processor import MalformedMessageError, ProcessOutcome
from finoffer.modules.product_catalog.models import Product
from finoffer.shared.outbox import OutboxEvent
from finoffer.shared.outbox_publisher import build_message_body
from finoffer.worker import process_message
from tests.conftest import OTHER_TENANT_ID

CUSTOMER_PAYLOAD = {
    "nome": "Paulo Ramos",
    "cpf_hash": "hashwrk001",
    "score_credito": 700,
    "renda_mensal": "5000.00",
    "segmento": "varejo",
    "historico_produtos": [],
}
ELIGIBLE_PRODUCT = {
    "nome": "Crédito Aberto",
    "slug": "credito-aberto",
    "tipo": "credito_pessoal",
    "eligibility_rules": {},
}
INELIGIBLE_PRODUCT = {
    "nome": "Crédito Restrito",
    "slug": "credito-restrito",
    "tipo": "credito_pessoal",
    "eligibility_rules": {"score_minimo": 900},
}


async def _request_application(
    client: AsyncClient, db: AsyncSession, product: dict
) -> tuple[uuid.UUID, dict]:
    """Create customer, product and application via the API; return (application_id, SQS message)."""
    cid = (await client.post("/v1/customers", json=CUSTOMER_PAYLOAD)).json()["id"]
    pid = (await client.post("/v1/products", json=product)).json()["id"]
    created = await client.post("/v1/applications", json={"customer_id": cid, "product_id": pid})
    assert created.status_code == 202, created.text
    application_id = uuid.UUID(created.json()["id"])

    event = (await db.execute(select(OutboxEvent))).scalar_one()
    message = {"MessageId": "m-1", "ReceiptHandle": "r-1", "Body": build_message_body(event)}
    await db.commit()
    return application_id, message


async def _status(db: AsyncSession, application_id: uuid.UUID) -> str:
    result = await db.execute(
        select(Application.status)
        .where(Application.id == application_id)
        .execution_options(populate_existing=True)
    )
    return result.scalar_one()


@pytest.fixture
def factory(db_engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(db_engine, expire_on_commit=False)


# ── Decision ──────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_eligible_proposal_is_approved(
    client: AsyncClient, db_session: AsyncSession, factory: async_sessionmaker[AsyncSession]
) -> None:
    app_id, message = await _request_application(client, db_session, ELIGIBLE_PRODUCT)

    outcome = await process_message(message, factory)

    assert outcome == ProcessOutcome.APPROVED
    assert await _status(db_session, app_id) == "APPROVED"


@pytest.mark.asyncio
async def test_ineligible_proposal_is_rejected(
    client: AsyncClient, db_session: AsyncSession, factory: async_sessionmaker[AsyncSession]
) -> None:
    app_id, message = await _request_application(client, db_session, INELIGIBLE_PRODUCT)

    outcome = await process_message(message, factory)

    assert outcome == ProcessOutcome.REJECTED
    assert await _status(db_session, app_id) == "REJECTED"


@pytest.mark.asyncio
async def test_missing_product_is_rejected(
    client: AsyncClient, db_session: AsyncSession, factory: async_sessionmaker[AsyncSession]
) -> None:
    app_id, message = await _request_application(client, db_session, ELIGIBLE_PRODUCT)
    await db_session.execute(delete(Product))
    await db_session.commit()

    outcome = await process_message(message, factory)

    assert outcome == ProcessOutcome.REJECTED
    assert await _status(db_session, app_id) == "REJECTED"


# ── Idempotency and state machine ─────────────────────────────────────────────


@pytest.mark.asyncio
async def test_duplicate_message_is_discarded_without_error(
    client: AsyncClient, db_session: AsyncSession, factory: async_sessionmaker[AsyncSession]
) -> None:
    app_id, message = await _request_application(client, db_session, ELIGIBLE_PRODUCT)

    first = await process_message(message, factory)
    second = await process_message(message, factory)

    assert first == ProcessOutcome.APPROVED
    assert second == ProcessOutcome.DUPLICATE
    assert await _status(db_session, app_id) == "APPROVED"


@pytest.mark.asyncio
@pytest.mark.parametrize("final", ["APPROVED", "REJECTED"])
async def test_final_state_is_never_changed(
    client: AsyncClient,
    db_session: AsyncSession,
    factory: async_sessionmaker[AsyncSession],
    final: str,
) -> None:
    app_id, message = await _request_application(client, db_session, ELIGIBLE_PRODUCT)
    await db_session.execute(
        update(Application).where(Application.id == app_id).values(status=final)
    )
    await db_session.commit()

    outcome = await process_message(message, factory)

    assert outcome == ProcessOutcome.DUPLICATE
    assert await _status(db_session, app_id) == final


@pytest.mark.asyncio
async def test_crash_after_claim_is_resumed_on_redelivery(
    client: AsyncClient,
    db_session: AsyncSession,
    factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app_id, message = await _request_application(client, db_session, ELIGIBLE_PRODUCT)

    def boom(*args: object, **kwargs: object) -> object:
        raise RuntimeError("worker crashed while deciding")

    monkeypatch.setattr(processor, "evaluate", boom)
    with pytest.raises(RuntimeError):
        await process_message(message, factory)
    assert await _status(db_session, app_id) == "PROCESSING"

    monkeypatch.undo()
    outcome = await process_message(message, factory)

    assert outcome == ProcessOutcome.APPROVED
    assert await _status(db_session, app_id) == "APPROVED"


# ── Tenant isolation ──────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_message_for_another_tenant_does_not_touch_the_application(
    client: AsyncClient, db_session: AsyncSession, factory: async_sessionmaker[AsyncSession]
) -> None:
    import json

    app_id, message = await _request_application(client, db_session, ELIGIBLE_PRODUCT)
    body = json.loads(message["Body"])
    body["tenant_id"] = str(OTHER_TENANT_ID)
    forged = {**message, "Body": json.dumps(body)}

    outcome = await process_message(forged, factory)

    assert outcome == ProcessOutcome.NOT_FOUND
    assert await _status(db_session, app_id) == "PENDING"


@pytest.mark.asyncio
async def test_worker_only_resolves_customer_and_product_inside_the_tenant(
    client: AsyncClient, db_session: AsyncSession, factory: async_sessionmaker[AsyncSession]
) -> None:
    """The application row, not the message payload, decides which customer/product to use."""
    import json

    app_id, message = await _request_application(client, db_session, INELIGIBLE_PRODUCT)
    body = json.loads(message["Body"])
    body["payload"]["product_id"] = str(uuid.uuid4())  # ignored by the worker
    tampered = {**message, "Body": json.dumps(body)}

    outcome = await process_message(tampered, factory)

    assert outcome == ProcessOutcome.REJECTED  # decided by the stored product's rules
    assert await _status(db_session, app_id) == "REJECTED"


# ── Malformed and unrelated messages ──────────────────────────────────────────


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "message",
    [
        {"MessageId": "m"},  # no Body
        {"Body": "not json"},
        {"Body": "[1, 2]"},
        {"Body": '{"event_type": "proposal_submitted", "payload": {}}'},
        {
            "Body": '{"event_type": "proposal_submitted", "correlation_id": "c", '
            '"tenant_id": "nope", "payload": {"proposal_id": "x"}}'
        },
    ],
)
async def test_malformed_message_raises_so_sqs_can_redrive_it(
    message: dict, factory: async_sessionmaker[AsyncSession]
) -> None:
    with pytest.raises(MalformedMessageError):
        await process_message(message, factory)


@pytest.mark.asyncio
async def test_unrelated_event_type_is_ignored(
    client: AsyncClient, db_session: AsyncSession, factory: async_sessionmaker[AsyncSession]
) -> None:
    import json

    app_id, message = await _request_application(client, db_session, ELIGIBLE_PRODUCT)
    body = json.loads(message["Body"])
    body["event_type"] = "proposal_status_changed"
    other = {**message, "Body": json.dumps(body)}

    outcome = await process_message(other, factory)

    assert outcome == ProcessOutcome.IGNORED
    assert await _status(db_session, app_id) == "PENDING"
