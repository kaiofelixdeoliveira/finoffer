"""AUD-02 — the proposal lifecycle is audited, atomically, without personal data."""

import json
import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from finoffer.modules.application_workflow import processor, service
from finoffer.modules.application_workflow.models import Application
from finoffer.modules.audit import service as audit_service
from finoffer.modules.audit.models import AuditEvent
from finoffer.modules.audit.service import list_audit_events
from finoffer.shared.outbox import OutboxEvent
from finoffer.shared.outbox_publisher import build_message_body
from finoffer.worker import process_message
from tests.conftest import OTHER_TENANT_ID, TEST_TENANT_ID

CUSTOMER = {
    "nome": "Renata Alves",
    "cpf_hash": "hashaudit9001",
    "score_credito": 700,
    "renda_mensal": "5000.00",
    "segmento": "varejo",
    "historico_produtos": [],
}
OPEN_PRODUCT = {
    "nome": "Crédito Auditado",
    "slug": "credito-auditado",
    "tipo": "credito_pessoal",
    "eligibility_rules": {},
}
RESTRICTED_PRODUCT = {
    **OPEN_PRODUCT,
    "slug": "credito-auditado-r",
    "eligibility_rules": {"score_minimo": 900},
}


@pytest.fixture
def factory(db_engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(db_engine, expire_on_commit=False)


async def _request(client: AsyncClient, db: AsyncSession, product: dict) -> tuple[uuid.UUID, dict]:
    cid = (await client.post("/v1/customers", json=CUSTOMER)).json()["id"]
    pid = (await client.post("/v1/products", json=product)).json()["id"]
    created = await client.post("/v1/applications", json={"customer_id": cid, "product_id": pid})
    assert created.status_code == 202, created.text
    event = (await db.execute(select(OutboxEvent))).scalar_one()
    message = {"MessageId": "m", "Body": build_message_body(event)}
    await db.commit()
    return uuid.UUID(created.json()["id"]), message


async def _trail(db: AsyncSession, app_id: uuid.UUID) -> list[AuditEvent]:
    await db.commit()
    result = await db.execute(
        select(AuditEvent)
        .where(AuditEvent.resource_id == app_id)
        .order_by(AuditEvent.occurred_at, AuditEvent.created_at)
        .execution_options(populate_existing=True)
    )
    return list(result.scalars().all())


async def _count(db: AsyncSession, model: type) -> int:
    return int((await db.execute(select(func.count()).select_from(model))).scalar_one())


# ── Creation ──────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_creation_is_audited_in_the_same_request(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    app_id, message = await _request(client, db_session, OPEN_PRODUCT)

    (event,) = await _trail(db_session, app_id)

    assert event.action == "application.created"
    assert event.actor_type == "api"
    assert event.resource_type == "application"
    assert event.tenant_id == TEST_TENANT_ID
    assert event.details["to"] == "PENDING"
    assert str(event.correlation_id) == json.loads(message["Body"])["correlation_id"]


# ── Worker transitions ────────────────────────────────────────────────────────


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("product", "final"),
    [(OPEN_PRODUCT, "approved"), (RESTRICTED_PRODUCT, "rejected")],
)
async def test_worker_audits_processing_then_the_final_state(
    client: AsyncClient,
    db_session: AsyncSession,
    factory: async_sessionmaker[AsyncSession],
    product: dict,
    final: str,
) -> None:
    app_id, message = await _request(client, db_session, product)

    await process_message(message, factory)

    trail = await _trail(db_session, app_id)
    assert [e.action for e in trail] == [
        "application.created",
        "application.processing",
        f"application.{final}",
    ]
    assert [e.actor_type for e in trail] == ["api", "worker", "worker"]
    assert trail[1].details == {"from": "PENDING", "to": "PROCESSING"}
    assert trail[2].details == {"from": "PROCESSING", "to": final.upper()}
    correlation = json.loads(message["Body"])["correlation_id"]
    assert {str(e.correlation_id) for e in trail} == {correlation}


@pytest.mark.asyncio
async def test_duplicate_message_adds_no_transition_event(
    client: AsyncClient, db_session: AsyncSession, factory: async_sessionmaker[AsyncSession]
) -> None:
    app_id, message = await _request(client, db_session, OPEN_PRODUCT)
    await process_message(message, factory)
    before = len(await _trail(db_session, app_id))

    await process_message(message, factory)

    assert len(await _trail(db_session, app_id)) == before == 3


@pytest.mark.asyncio
async def test_resume_after_a_crash_does_not_repeat_the_processing_event(
    client: AsyncClient,
    db_session: AsyncSession,
    factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app_id, message = await _request(client, db_session, OPEN_PRODUCT)

    def boom(*args: object, **kwargs: object) -> object:
        raise RuntimeError("worker crashed while deciding")

    monkeypatch.setattr(processor, "evaluate", boom)
    with pytest.raises(RuntimeError):
        await process_message(message, factory)
    monkeypatch.undo()
    await process_message(message, factory)

    actions = [e.action for e in await _trail(db_session, app_id)]
    assert actions == ["application.created", "application.processing", "application.approved"]


@pytest.mark.asyncio
async def test_message_for_another_tenant_writes_no_audit_event(
    client: AsyncClient, db_session: AsyncSession, factory: async_sessionmaker[AsyncSession]
) -> None:
    app_id, message = await _request(client, db_session, OPEN_PRODUCT)
    body = json.loads(message["Body"])
    body["tenant_id"] = str(OTHER_TENANT_ID)

    await process_message({**message, "Body": json.dumps(body)}, factory)

    assert [e.action for e in await _trail(db_session, app_id)] == ["application.created"]
    assert await list_audit_events(db_session, OTHER_TENANT_ID) == []


# ── Atomicity: a failed audit write undoes the transition ─────────────────────


@pytest.mark.asyncio
async def test_failed_audit_on_creation_leaves_no_application(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    cid = (await client.post("/v1/customers", json=CUSTOMER)).json()["id"]
    pid = (await client.post("/v1/products", json=OPEN_PRODUCT)).json()["id"]
    await db_session.commit()

    async def broken(*args: object, **kwargs: object) -> object:
        raise RuntimeError("audit store unavailable")

    monkeypatch.setattr(service, "record_audit_event", broken)
    with pytest.raises(RuntimeError):
        await client.post("/v1/applications", json={"customer_id": cid, "product_id": pid})
    await db_session.rollback()  # what get_db_session does when the request fails

    assert await _count(db_session, Application) == 0
    assert await _count(db_session, OutboxEvent) == 0
    assert await _count(db_session, AuditEvent) == 0


@pytest.mark.asyncio
async def test_failed_audit_on_claim_leaves_the_application_pending(
    client: AsyncClient,
    db_session: AsyncSession,
    factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app_id, message = await _request(client, db_session, OPEN_PRODUCT)

    async def broken(*args: object, **kwargs: object) -> object:
        raise RuntimeError("audit store unavailable")

    monkeypatch.setattr(processor, "record_audit_event", broken)
    with pytest.raises(RuntimeError):
        await process_message(message, factory)

    status = await db_session.execute(
        select(Application.status)
        .where(Application.id == app_id)
        .execution_options(populate_existing=True)
    )
    assert status.scalar_one() == "PENDING"
    assert [e.action for e in await _trail(db_session, app_id)] == ["application.created"]


@pytest.mark.asyncio
async def test_failed_audit_on_the_decision_keeps_the_application_processing(
    client: AsyncClient,
    db_session: AsyncSession,
    factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app_id, message = await _request(client, db_session, OPEN_PRODUCT)
    real = audit_service.record_audit_event

    async def fail_on_final(*args: object, **kwargs: object) -> AuditEvent:
        if kwargs.get("action") == "application.approved":
            raise RuntimeError("audit store unavailable")
        return await real(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(processor, "record_audit_event", fail_on_final)
    with pytest.raises(RuntimeError):
        await process_message(message, factory)

    status = await db_session.execute(
        select(Application.status)
        .where(Application.id == app_id)
        .execution_options(populate_existing=True)
    )
    assert status.scalar_one() == "PROCESSING"
    actions = [e.action for e in await _trail(db_session, app_id)]
    assert actions == ["application.created", "application.processing"]


# ── No personal data ──────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_audit_details_hold_only_identifiers_and_statuses(
    client: AsyncClient, db_session: AsyncSession, factory: async_sessionmaker[AsyncSession]
) -> None:
    app_id, message = await _request(client, db_session, OPEN_PRODUCT)
    await process_message(message, factory)

    statuses = {"PENDING", "PROCESSING", "APPROVED", "REJECTED"}
    for event in await _trail(db_session, app_id):
        assert set(event.details) <= {"from", "to", "customer_id", "product_id"}
        for value in event.details.values():
            assert value in statuses or uuid.UUID(value)
        blob = json.dumps(event.details)
        for personal in (CUSTOMER["nome"], CUSTOMER["cpf_hash"], "5000", "700"):
            assert personal not in blob
