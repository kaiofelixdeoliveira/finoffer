"""AUD-05 — Hardening: tenant isolation, full trail, no personal data, no audit router, flag off."""

import json
import uuid
from collections.abc import Iterator
from typing import Any

import pytest
import structlog
from httpx import ASGITransport, AsyncClient
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from opentelemetry.sdk.metrics import MeterProvider  # noqa: F401  (documents the reader's origin)
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from finoffer import worker
from finoffer.config import settings
from finoffer.main import app as real_app
from finoffer.modules.application_workflow.processor import ProcessOutcome
from finoffer.modules.audit.models import AuditEvent
from finoffer.modules.audit.service import list_audit_events
from finoffer.shared import metrics, outbox_publisher, telemetry
from finoffer.shared.outbox_publisher import publish_pending
from finoffer.shared.structured_logging import SHARED_PROCESSORS
from finoffer.worker import process_message
from tests.conftest import OTHER_TENANT_ID, TEST_TENANT_ID

QUEUE = "https://sqs.example/queue"

# Deliberately distinctive, so a leak cannot be confused with an identifier or a number.
PERSONAL = {
    "nome": "Rosana Albuquerque Teixeira",
    "cpf_hash": "hash-cpf-9f3a7c21e5",
    "renda_mensal": "7777.77",
}
CUSTOMER = {**PERSONAL, "score_credito": 700, "segmento": "varejo", "historico_produtos": []}
OPEN_PRODUCT = {
    "nome": "Crédito Blindado",
    "slug": "credito-blindado",
    "tipo": "credito_pessoal",
    "eligibility_rules": {},
}


class RecordingSqs:
    def __init__(self) -> None:
        self.bodies: list[str] = []

    def send_message(self, *, QueueUrl: str, MessageBody: str) -> object:  # noqa: N803
        self.bodies.append(MessageBody)
        return {}


def _tenant_client(tenant_id: uuid.UUID) -> AsyncClient:
    return AsyncClient(
        transport=ASGITransport(app=real_app),
        base_url="http://test",
        headers={"X-Tenant-Id": str(tenant_id)},
    )


async def _request(
    client: AsyncClient, cpf: str, slug: str, headers: dict[str, str] | None = None
) -> uuid.UUID:
    customer = {**CUSTOMER, "cpf_hash": cpf}
    cid = (await client.post("/v1/customers", json=customer)).json()["id"]
    pid = (await client.post("/v1/products", json={**OPEN_PRODUCT, "slug": slug})).json()["id"]
    created = await client.post(
        "/v1/applications", json={"customer_id": cid, "product_id": pid}, headers=headers
    )
    assert created.status_code == 202, created.text
    return uuid.UUID(created.json()["id"])


async def _run_pipeline(
    db: AsyncSession, factory: async_sessionmaker[AsyncSession]
) -> tuple[RecordingSqs, list[ProcessOutcome]]:
    """Publish every pending outbox event to a fake SQS and hand each message to the worker."""
    await db.commit()
    sqs = RecordingSqs()
    await publish_pending(db, sqs, QUEUE, batch_size=50)
    await db.commit()
    return sqs, [await process_message({"Body": body}, factory) for body in sqs.bodies]


@pytest.fixture
def factory(db_engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(db_engine, expire_on_commit=False)


# ── Tenant isolation ──────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_each_tenant_has_its_own_complete_trail_and_cannot_read_the_other(
    client: AsyncClient, db_session: AsyncSession, factory: async_sessionmaker[AsyncSession]
) -> None:
    async with _tenant_client(OTHER_TENANT_ID) as other:
        a_id = await _request(client, "cpf-iso-a", "iso-a")
        b_id = await _request(other, "cpf-iso-b", "iso-b")
        _, outcomes = await _run_pipeline(db_session, factory)

    assert sorted(o.value for o in outcomes) == ["APPROVED", "APPROVED"]
    expected = ["application.created", "application.processing", "application.approved"]
    for tenant, own, foreign in ((TEST_TENANT_ID, a_id, b_id), (OTHER_TENANT_ID, b_id, a_id)):
        trail = await list_audit_events(db_session, tenant, "application", own)
        assert [e.action for e in trail] == expected
        assert {e.tenant_id for e in trail} == {tenant}
        # The other tenant's proposal is invisible, even when asked for by its exact id.
        assert await list_audit_events(db_session, tenant, "application", foreign) == []
        everything = await list_audit_events(db_session, tenant)
        assert foreign not in {e.resource_id for e in everything}


# ── Complete trail ────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_an_approved_proposal_leaves_created_processing_approved_in_order(
    client: AsyncClient, db_session: AsyncSession, factory: async_sessionmaker[AsyncSession]
) -> None:
    app_id = await _request(client, "cpf-trail", "trail")
    sqs, outcomes = await _run_pipeline(db_session, factory)

    trail = await list_audit_events(db_session, TEST_TENANT_ID, "application", app_id)

    assert outcomes == [ProcessOutcome.APPROVED]
    assert [e.action for e in trail] == [
        "application.created",
        "application.processing",
        "application.approved",
    ]
    assert [e.actor_type for e in trail] == ["api", "worker", "worker"]
    assert trail[0].occurred_at <= trail[1].occurred_at <= trail[2].occurred_at
    correlation = json.loads(sqs.bodies[0])["correlation_id"]
    assert {str(e.correlation_id) for e in trail} == {correlation}
    assert [e.details.get("to") for e in trail] == ["PENDING", "PROCESSING", "APPROVED"]


# ── No audit router ───────────────────────────────────────────────────────────


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "path", ["/v1/audit", "/v1/audit/events", f"/v1/audit/{uuid.uuid4()}", "/audit"]
)
async def test_no_audit_route_is_reachable(client: AsyncClient, path: str) -> None:
    assert (await client.get(path)).status_code == 404
    assert (await client.post(path, json={})).status_code in (404, 405)


def test_no_audit_route_is_documented_or_mounted() -> None:
    paths = [getattr(route, "path", "") for route in real_app.routes]
    documented = list(real_app.openapi()["paths"])

    assert not [p for p in paths + documented if "audit" in p.lower()]


# ── No personal data anywhere ─────────────────────────────────────────────────


@pytest.fixture
def telemetry_on(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(settings, "otel_enabled", True)
    monkeypatch.setattr(metrics, "app_metrics", metrics.app_metrics)  # restored on teardown
    real_app.middleware_stack = None  # instrument before the first request (see test_observability)
    yield
    SQLAlchemyInstrumentor().uninstrument()
    FastAPIInstrumentor.uninstrument_app(real_app)
    real_app.middleware_stack = None


@pytest.fixture
def captured_logs() -> Iterator[list[dict[str, Any]]]:
    events: list[dict[str, Any]] = []

    def collect(_: Any, __: str, event_dict: dict[str, Any]) -> dict[str, Any]:
        events.append(dict(event_dict))
        raise structlog.DropEvent

    structlog.configure(processors=[*SHARED_PROCESSORS, collect])
    yield events
    structlog.reset_defaults()


@pytest.mark.asyncio
async def test_personal_data_never_reaches_audit_spans_metrics_logs_or_the_queue(
    telemetry_on: None,
    client: AsyncClient,
    db_session: AsyncSession,
    db_engine: AsyncEngine,
    factory: async_sessionmaker[AsyncSession],
    captured_logs: list[dict[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    exporter = InMemorySpanExporter()
    reader = InMemoryMetricReader()
    assert (
        telemetry.setup_telemetry(
            real_app, span_exporter=exporter, metric_reader=reader, engine=db_engine.sync_engine
        )
        is not None
    )
    manual = TracerProvider()
    manual.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr(worker, "tracer", manual.get_tracer("test"))
    monkeypatch.setattr(outbox_publisher, "tracer", manual.get_tracer("test"))

    # The caller tries to smuggle personal data in through the correlation header.
    app_id = await _request(client, "cpf-pii", "pii", {"X-Request-Id": PERSONAL["nome"]})
    sqs, outcomes = await _run_pipeline(db_session, factory)
    assert outcomes == [ProcessOutcome.APPROVED]
    queued = json.loads(sqs.bodies[0])["payload"]["request_id"]
    assert str(uuid.UUID(queued)) == queued  # replaced by a generated UUID

    audit_rows = (await db_session.execute(select(AuditEvent))).scalars().all()
    audit = [
        {c.name: getattr(row, c.name) for c in AuditEvent.__table__.columns} for row in audit_rows
    ]
    spans = [
        {
            "name": span.name,
            "attributes": dict(span.attributes or {}),
            "events": [dict(e.attributes or {}) for e in span.events],
        }
        for span in exporter.get_finished_spans()
    ]
    metric_labels = []
    data = reader.get_metrics_data()
    for resource in data.resource_metrics if data else []:
        for scope in resource.scope_metrics:
            for metric in scope.metrics:
                metric_labels += [dict(p.attributes or {}) for p in metric.data.data_points]

    assert audit and spans and metric_labels and captured_logs  # the scan is not vacuous
    assert app_id in {row.resource_id for row in audit_rows}
    surfaces = {
        "audit": audit,
        "spans": spans,
        "metrics": metric_labels,
        "logs": captured_logs,
        "queue": sqs.bodies,
    }
    for surface, content in surfaces.items():
        blob = json.dumps(content, default=str)
        for label, secret in {**PERSONAL, "cpf": "cpf-pii"}.items():
            assert secret not in blob, f"{label} leaked into {surface}"


# ── Telemetry off, no collector ───────────────────────────────────────────────


@pytest.mark.asyncio
async def test_the_whole_flow_works_with_telemetry_off_and_never_reaches_for_a_collector(
    client: AsyncClient,
    db_session: AsyncSession,
    factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "otel_enabled", False)

    def no_collector(*args: object, **kwargs: object) -> object:
        raise AssertionError("an OTLP exporter was created with the flag off")

    monkeypatch.setattr(
        "opentelemetry.exporter.otlp.proto.grpc.trace_exporter.OTLPSpanExporter", no_collector
    )
    monkeypatch.setattr(
        "opentelemetry.exporter.otlp.proto.grpc.metric_exporter.OTLPMetricExporter", no_collector
    )
    before = metrics.app_metrics

    assert telemetry.setup_telemetry(real_app) is None
    app_id = await _request(client, "cpf-off", "off")
    _, outcomes = await _run_pipeline(db_session, factory)

    assert outcomes == [ProcessOutcome.APPROVED]
    trail = await list_audit_events(db_session, TEST_TENANT_ID, "application", app_id)
    assert [e.action for e in trail] == [
        "application.created",
        "application.processing",
        "application.approved",
    ]
    assert metrics.app_metrics is before
    assert not getattr(real_app, "_is_instrumented_by_opentelemetry", False)
    assert not SQLAlchemyInstrumentor().is_instrumented_by_opentelemetry
