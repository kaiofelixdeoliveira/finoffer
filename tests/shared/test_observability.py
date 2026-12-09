"""Unit tests for AUD-03 — OpenTelemetry foundation, request_id and structured logs."""

import json
import uuid
from collections.abc import Iterator
from typing import Any

import pytest
import structlog
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from finoffer import worker
from finoffer.config import settings
from finoffer.dependencies import TenantId
from finoffer.main import app as real_app
from finoffer.modules.application_workflow.models import Application
from finoffer.shared import outbox_publisher, telemetry
from finoffer.shared.outbox import OutboxEvent
from finoffer.shared.outbox_publisher import build_message_body, run_outbox_publisher
from finoffer.shared.request_context import (
    REQUEST_ID_HEADER,
    RequestIdMiddleware,
    current_request_id,
    sanitize_request_id,
)
from finoffer.shared.structured_logging import SHARED_PROCESSORS
from finoffer.worker import process_message
from tests.conftest import TEST_TENANT_ID

CPF_LIKE = "123.456.789-09"


@pytest.fixture
def exporter() -> InMemorySpanExporter:
    return InMemorySpanExporter()


@pytest.fixture
def captured_logs() -> Iterator[list[dict[str, Any]]]:
    """Run the real shared processor chain, ending in a collector instead of a renderer."""
    events: list[dict[str, Any]] = []

    def collect(_: Any, __: str, event_dict: dict[str, Any]) -> dict[str, Any]:
        events.append(dict(event_dict))
        raise structlog.DropEvent

    structlog.configure(processors=[*SHARED_PROCESSORS, collect])
    yield events
    structlog.reset_defaults()


def _local_tracer(exporter: InMemorySpanExporter) -> Any:
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    return provider.get_tracer("test")


def _probe_app() -> FastAPI:
    """A tiny app with the real middleware and tenant dependency, to observe request logs."""
    probe = FastAPI()
    probe.add_middleware(RequestIdMiddleware)
    log = structlog.get_logger("probe")

    @probe.get("/ping")
    async def ping(tenant_id: TenantId) -> dict[str, str | None]:
        log.info("handled_request")
        return {"request_id": current_request_id()}

    return probe


# ── sanitize_request_id ───────────────────────────────────────────────────────


def test_a_canonical_uuid_is_reused() -> None:
    value = str(uuid.uuid4())
    assert sanitize_request_id(value) == value
    assert sanitize_request_id(value.upper()) == value


@pytest.mark.parametrize(
    "raw",
    [
        None,
        "",
        CPF_LIKE,
        "Maria da Silva",
        "not-a-uuid",
        "{" + str(uuid.uuid4()) + "}",
        "urn:uuid:" + str(uuid.uuid4()),
        uuid.uuid4().hex,
        "a" * 500,
    ],
)
def test_anything_else_is_replaced_by_a_generated_uuid(raw: str | None) -> None:
    result = sanitize_request_id(raw)

    assert result != raw
    assert str(uuid.UUID(result)) == result


# ── request_id at the HTTP edge ───────────────────────────────────────────────


@pytest.mark.asyncio
async def test_a_valid_header_is_reused_and_echoed(captured_logs: list[dict[str, Any]]) -> None:
    rid = str(uuid.uuid4())
    async with AsyncClient(transport=ASGITransport(app=_probe_app()), base_url="http://t") as c:
        r = await c.get(
            "/ping", headers={REQUEST_ID_HEADER: rid, "X-Tenant-Id": str(TEST_TENANT_ID)}
        )

    assert r.json()["request_id"] == rid
    assert r.headers[REQUEST_ID_HEADER] == rid
    (log,) = [e for e in captured_logs if e["event"] == "handled_request"]
    assert log["request_id"] == rid
    assert log["tenant_id"] == str(TEST_TENANT_ID)


@pytest.mark.asyncio
async def test_a_missing_header_gets_a_generated_uuid() -> None:
    async with AsyncClient(transport=ASGITransport(app=_probe_app()), base_url="http://t") as c:
        r = await c.get("/ping", headers={"X-Tenant-Id": str(TEST_TENANT_ID)})

    assert str(uuid.UUID(r.headers[REQUEST_ID_HEADER])) == r.headers[REQUEST_ID_HEADER]


@pytest.mark.asyncio
async def test_a_personal_looking_header_never_reaches_logs_spans_or_the_response(
    captured_logs: list[dict[str, Any]], exporter: InMemorySpanExporter
) -> None:
    probe = _probe_app()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    FastAPIInstrumentor.instrument_app(probe, tracer_provider=provider)
    try:
        async with AsyncClient(transport=ASGITransport(app=probe), base_url="http://t") as c:
            r = await c.get(
                "/ping", headers={REQUEST_ID_HEADER: CPF_LIKE, "X-Tenant-Id": str(TEST_TENANT_ID)}
            )
    finally:
        FastAPIInstrumentor.uninstrument_app(probe)

    request_id = r.headers[REQUEST_ID_HEADER]
    assert request_id != CPF_LIKE
    assert str(uuid.UUID(request_id)) == request_id
    everything = json.dumps(
        [captured_logs, [dict(s.attributes or {}) for s in exporter.get_finished_spans()]],
        default=str,
    )
    assert CPF_LIKE not in everything
    assert request_id in everything


@pytest.mark.asyncio
async def test_request_context_does_not_leak_into_the_next_request(
    captured_logs: list[dict[str, Any]],
) -> None:
    probe = _probe_app()
    async with AsyncClient(transport=ASGITransport(app=probe), base_url="http://t") as c:
        await c.get("/ping", headers={"X-Tenant-Id": str(TEST_TENANT_ID)})

    assert current_request_id() is None
    assert structlog.contextvars.get_contextvars() == {}


@pytest.mark.asyncio
async def test_the_real_app_echoes_a_request_id(client: AsyncClient) -> None:
    r = await client.get("/health")

    assert str(uuid.UUID(r.headers[REQUEST_ID_HEADER])) == r.headers[REQUEST_ID_HEADER]


# ── Logs carry the trace ──────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_logs_inside_a_span_carry_trace_and_span_ids(
    captured_logs: list[dict[str, Any]], exporter: InMemorySpanExporter
) -> None:
    tracer = _local_tracer(exporter)
    with tracer.start_as_current_span("unit") as span:
        structlog.get_logger("t").info("inside")
    structlog.get_logger("t").info("outside")

    inside, outside = captured_logs
    context = span.get_span_context()
    assert inside["trace_id"] == format(context.trace_id, "032x")
    assert inside["span_id"] == format(context.span_id, "016x")
    assert "trace_id" not in outside


# ── setup_telemetry ───────────────────────────────────────────────────────────


@pytest.fixture
def telemetry_on(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(settings, "otel_enabled", True)
    yield
    SQLAlchemyInstrumentor().uninstrument()
    FastAPIInstrumentor.uninstrument_app(real_app)


def test_nothing_is_instrumented_when_the_flag_is_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "otel_enabled", False)

    assert telemetry.setup_telemetry(real_app) is None
    assert not getattr(real_app, "_is_instrumented_by_opentelemetry", False)
    assert not SQLAlchemyInstrumentor().is_instrumented_by_opentelemetry


@pytest.mark.asyncio
async def test_fastapi_and_sqlalchemy_produce_spans_when_the_flag_is_on(
    telemetry_on: None,
    exporter: InMemorySpanExporter,
    db_engine: AsyncEngine,
    client: AsyncClient,
) -> None:
    provider = telemetry.setup_telemetry(
        real_app, span_exporter=exporter, engine=db_engine.sync_engine
    )
    assert provider is not None

    rid = str(uuid.uuid4())
    r = await client.post(
        "/v1/customers",
        headers={REQUEST_ID_HEADER: rid},
        json={
            "nome": "Teste",
            "cpf_hash": "hashobs001",
            "score_credito": 700,
            "renda_mensal": "5000.00",
            "segmento": "varejo",
            "historico_produtos": [],
        },
    )
    assert r.status_code == 201

    spans = exporter.get_finished_spans()
    http = [s for s in spans if "POST /v1/customers" in s.name]
    assert http, [s.name for s in spans]
    assert any(s.attributes and s.attributes.get("request_id") == rid for s in http)
    db_spans = [s for s in spans if s.attributes and s.attributes.get("db.system")]
    assert db_spans, [s.name for s in spans]


@pytest.mark.asyncio
async def test_a_failing_setup_does_not_stop_the_app(
    monkeypatch: pytest.MonkeyPatch, client: AsyncClient
) -> None:
    monkeypatch.setattr(settings, "otel_enabled", True)

    def unreachable(*args: object, **kwargs: object) -> object:
        raise RuntimeError("collector unreachable")

    monkeypatch.setattr(
        "opentelemetry.exporter.otlp.proto.grpc.trace_exporter.OTLPSpanExporter", unreachable
    )

    assert telemetry.setup_telemetry(real_app) is None
    assert (await client.get("/health")).status_code == 200


# ── request_id reaches the worker ─────────────────────────────────────────────

CUSTOMER = {
    "nome": "Larissa Prado",
    "cpf_hash": "hashobs002",
    "score_credito": 700,
    "renda_mensal": "5000.00",
    "segmento": "varejo",
    "historico_produtos": [],
}
PRODUCT = {
    "nome": "Crédito Observado",
    "slug": "credito-observado",
    "tipo": "credito_pessoal",
    "eligibility_rules": {},
}


async def _application_message(
    client: AsyncClient, db: AsyncSession, headers: dict[str, str]
) -> tuple[uuid.UUID, dict[str, Any], OutboxEvent]:
    cid = (await client.post("/v1/customers", json=CUSTOMER)).json()["id"]
    pid = (await client.post("/v1/products", json=PRODUCT)).json()["id"]
    created = await client.post(
        "/v1/applications", json={"customer_id": cid, "product_id": pid}, headers=headers
    )
    assert created.status_code == 202, created.text
    event = (await db.execute(select(OutboxEvent))).scalar_one()
    await db.commit()
    return (
        uuid.UUID(created.json()["id"]),
        {"MessageId": "m-1", "Body": build_message_body(event)},
        event,
    )


@pytest.mark.asyncio
async def test_request_id_travels_through_the_outbox_to_the_worker(
    client: AsyncClient,
    db_session: AsyncSession,
    db_engine: AsyncEngine,
    exporter: InMemorySpanExporter,
    captured_logs: list[dict[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rid = str(uuid.uuid4())
    app_id, message, event = await _application_message(
        client, db_session, {REQUEST_ID_HEADER: rid}
    )
    assert event.payload["request_id"] == rid
    assert event.payload["correlation_id"] == str(event.id)  # idempotency key stays distinct

    monkeypatch.setattr(worker, "tracer", _local_tracer(exporter))
    captured_logs.clear()
    await process_message(message, async_sessionmaker(db_engine, expire_on_commit=False))

    (span,) = [s for s in exporter.get_finished_spans() if s.name == "worker.process_message"]
    assert span.attributes is not None
    assert span.attributes["request_id"] == rid
    assert span.attributes["correlation_id"] == str(event.id)
    assert span.attributes["tenant_id"] == str(TEST_TENANT_ID)
    assert span.attributes["message_id"] == "m-1"
    assert span.attributes["outcome"] == "APPROVED"
    (log,) = [e for e in captured_logs if e["event"] == "message_processed"]
    assert (log["request_id"], log["correlation_id"], log["tenant_id"]) == (
        rid,
        str(event.id),
        str(TEST_TENANT_ID),
    )
    assert log["trace_id"] == format(span.context.trace_id, "032x")
    stored = await db_session.execute(
        select(Application.status)
        .where(Application.id == app_id)
        .execution_options(populate_existing=True)
    )
    assert stored.scalar_one() == "APPROVED"


@pytest.mark.asyncio
async def test_an_invalid_header_never_reaches_the_outbox_payload(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    _, _, event = await _application_message(client, db_session, {REQUEST_ID_HEADER: CPF_LIKE})

    assert CPF_LIKE not in json.dumps(event.payload)
    assert str(uuid.UUID(event.payload["request_id"])) == event.payload["request_id"]


@pytest.mark.asyncio
async def test_a_tampered_request_id_in_the_message_is_dropped_by_the_worker(
    client: AsyncClient,
    db_session: AsyncSession,
    db_engine: AsyncEngine,
    exporter: InMemorySpanExporter,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, message, _ = await _application_message(client, db_session, {})
    body = json.loads(message["Body"])
    body["payload"]["request_id"] = CPF_LIKE
    monkeypatch.setattr(worker, "tracer", _local_tracer(exporter))

    await process_message(
        {**message, "Body": json.dumps(body)}, async_sessionmaker(db_engine, expire_on_commit=False)
    )

    (span,) = exporter.get_finished_spans()
    assert span.attributes is not None
    assert "request_id" not in span.attributes
    assert CPF_LIKE not in json.dumps(dict(span.attributes))


# ── Outbox publisher span ─────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_each_publisher_round_has_a_span_with_batch_and_published_counts(
    db_engine: AsyncEngine,
    db_session: AsyncSession,
    exporter: InMemorySpanExporter,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for _ in range(3):
        db_session.add(
            OutboxEvent(
                tenant_id=TEST_TENANT_ID,
                aggregate="application",
                event_type="proposal_submitted",
                payload={},
            )
        )
    await db_session.commit()

    class Sqs:
        def send_message(self, *, QueueUrl: str, MessageBody: str) -> object:  # noqa: N803
            return {}

    monkeypatch.setattr(outbox_publisher, "tracer", _local_tracer(exporter))
    rounds = iter([False, True])
    await run_outbox_publisher(
        async_sessionmaker(db_engine, expire_on_commit=False),
        Sqs(),
        "queue",
        0,
        2,
        lambda: next(rounds),
    )

    (span,) = exporter.get_finished_spans()
    assert span.name == "outbox.publish"
    assert span.attributes is not None
    assert span.attributes["batch_size"] == 2
    assert span.attributes["published_count"] == 2
