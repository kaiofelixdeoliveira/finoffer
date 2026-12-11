"""Unit tests for AUD-03 — OpenTelemetry foundation and structured logs."""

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
from opentelemetry.trace import StatusCode
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from finoffer import worker
from finoffer.config import settings
from finoffer.dependencies import TenantId
from finoffer.main import app as real_app
from finoffer.modules.application_workflow.models import Application
from finoffer.modules.application_workflow.processor import MalformedMessageError
from finoffer.shared import outbox_publisher, telemetry
from finoffer.shared.outbox import OutboxEvent
from finoffer.shared.outbox_publisher import build_message_body, run_outbox_publisher
from finoffer.shared.request_context import (
    REQUEST_ID_HEADER,
    RequestContextMiddleware,
    sanitize_request_id,
    unhandled_exception_handler,
    valid_request_id,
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
    probe.add_middleware(RequestContextMiddleware)
    probe.add_exception_handler(Exception, unhandled_exception_handler)
    log = structlog.get_logger("probe")

    @probe.get("/ping")
    async def ping(tenant_id: TenantId) -> dict[str, str]:
        log.info("handled_request")
        return {"ok": "true"}

    @probe.get("/boom")
    async def boom() -> dict[str, str]:
        raise RuntimeError("unexpected")

    return probe


def _handled(logs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [e for e in logs if e["event"] == "handled_request"]


# ── Request log context ───────────────────────────────────────────────────────


def test_only_a_canonical_uuid_is_adopted_and_it_is_normalised_to_lowercase() -> None:
    value = str(uuid.uuid4())

    assert valid_request_id(value) == value
    assert valid_request_id(value.upper()) == value
    assert sanitize_request_id(value) == value


@pytest.mark.parametrize(
    "raw",
    [
        None,
        42,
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
def test_anything_else_is_replaced_by_a_generated_uuid(raw: object) -> None:
    assert valid_request_id(raw) is None
    replaced = sanitize_request_id(raw)
    assert replaced != raw
    assert str(uuid.UUID(replaced)) == replaced


@pytest.mark.asyncio
async def test_a_request_without_the_header_gets_a_generated_id_in_its_logs_and_response(
    captured_logs: list[dict[str, Any]],
) -> None:
    async with AsyncClient(transport=ASGITransport(app=_probe_app()), base_url="http://t") as c:
        first = await c.get("/ping", headers={"X-Tenant-Id": str(TEST_TENANT_ID)})
        second = await c.get("/ping", headers={"X-Tenant-Id": str(TEST_TENANT_ID)})

    log_one, log_two = _handled(captured_logs)
    assert log_one["request_id"] == first.headers[REQUEST_ID_HEADER]
    assert log_two["request_id"] == second.headers[REQUEST_ID_HEADER]
    assert log_one["request_id"] != log_two["request_id"]
    assert str(uuid.UUID(log_one["request_id"])) == log_one["request_id"]
    assert log_one["tenant_id"] == str(TEST_TENANT_ID)
    assert "correlation_id" not in log_one  # the idempotency key keeps its own name


@pytest.mark.asyncio
async def test_a_canonical_uuid_header_is_adopted_logged_traced_and_echoed(
    captured_logs: list[dict[str, Any]], exporter: InMemorySpanExporter
) -> None:
    supplied = str(uuid.uuid4())
    probe = _probe_app()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    FastAPIInstrumentor.instrument_app(probe, tracer_provider=provider)
    try:
        async with AsyncClient(transport=ASGITransport(app=probe), base_url="http://t") as c:
            r = await c.get(
                "/ping",
                headers={REQUEST_ID_HEADER: supplied.upper(), "X-Tenant-Id": str(TEST_TENANT_ID)},
            )
    finally:
        FastAPIInstrumentor.uninstrument_app(probe)

    assert r.headers[REQUEST_ID_HEADER] == supplied
    (log,) = _handled(captured_logs)
    assert log["request_id"] == supplied
    span_attributes = [dict(sp.attributes or {}) for sp in exporter.get_finished_spans()]
    assert any(a.get("request_id") == supplied for a in span_attributes)


@pytest.mark.asyncio
@pytest.mark.parametrize("supplied", [CPF_LIKE, "Maria da Silva", "x" * 300, uuid.uuid4().hex])
async def test_an_invalid_header_is_replaced_and_never_reaches_logs_spans_or_the_response(
    captured_logs: list[dict[str, Any]], exporter: InMemorySpanExporter, supplied: str
) -> None:
    probe = _probe_app()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    FastAPIInstrumentor.instrument_app(probe, tracer_provider=provider)
    try:
        async with AsyncClient(transport=ASGITransport(app=probe), base_url="http://t") as c:
            r = await c.get(
                "/ping", headers={REQUEST_ID_HEADER: supplied, "X-Tenant-Id": str(TEST_TENANT_ID)}
            )
    finally:
        FastAPIInstrumentor.uninstrument_app(probe)

    adopted = r.headers[REQUEST_ID_HEADER]
    assert adopted != supplied
    assert str(uuid.UUID(adopted)) == adopted
    (log,) = _handled(captured_logs)
    assert log["request_id"] == adopted
    span_attributes = [dict(sp.attributes or {}) for sp in exporter.get_finished_spans()]
    assert supplied not in json.dumps(
        [captured_logs, span_attributes, dict(r.headers)], default=str
    )


@pytest.mark.asyncio
async def test_an_unhandled_error_still_returns_the_request_id() -> None:
    supplied = str(uuid.uuid4())
    transport = ASGITransport(app=_probe_app(), raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://t") as c:
        r = await c.get("/boom", headers={REQUEST_ID_HEADER: supplied})

    assert r.status_code == 500
    assert r.text == "Internal Server Error"  # Starlette's default body is unchanged
    assert r.headers[REQUEST_ID_HEADER] == supplied


@pytest.mark.asyncio
async def test_an_unhandled_error_is_logged_with_the_id_the_client_received(
    captured_logs: list[dict[str, Any]],
) -> None:
    transport = ASGITransport(app=_probe_app(), raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://t") as c:
        r = await c.get("/boom?customer=Maria+da+Silva")

    (log,) = [e for e in captured_logs if e["event"] == "unhandled_exception"]
    assert log["request_id"] == r.headers[REQUEST_ID_HEADER]
    assert log["level"] == "error"
    assert (log["method"], log["path"]) == ("GET", "/boom")
    assert "RuntimeError" in log["exception"] and "unexpected" in log["exception"]
    assert "Maria" not in json.dumps(log, default=str)  # the query string is not logged


@pytest.mark.asyncio
async def test_the_real_app_returns_a_request_id_on_every_response(client: AsyncClient) -> None:
    ok = await client.get("/health")
    missing = await client.get("/v1/does-not-exist")

    for response in (ok, missing):
        assert (
            str(uuid.UUID(response.headers[REQUEST_ID_HEADER]))
            == response.headers[REQUEST_ID_HEADER]
        )


@pytest.mark.asyncio
async def test_browsers_may_read_the_request_id_header_cross_origin(client: AsyncClient) -> None:
    r = await client.get("/health", headers={"Origin": "http://localhost:3000"})

    assert REQUEST_ID_HEADER in r.headers.get("access-control-expose-headers", "")


@pytest.mark.asyncio
async def test_request_context_does_not_leak_into_the_next_request(
    captured_logs: list[dict[str, Any]],
) -> None:
    async with AsyncClient(transport=ASGITransport(app=_probe_app()), base_url="http://t") as c:
        await c.get("/ping", headers={"X-Tenant-Id": str(TEST_TENANT_ID)})

    assert structlog.contextvars.get_contextvars() == {}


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
    # Starlette caches the middleware stack on the first request, and instrumenting after that
    # does nothing. Other test modules have already served requests through real_app, so reset
    # the cache here. Production is unaffected: main.py instruments at import, before any request.
    real_app.middleware_stack = None
    yield
    SQLAlchemyInstrumentor().uninstrument()
    FastAPIInstrumentor.uninstrument_app(real_app)
    real_app.middleware_stack = None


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

    r = await client.post(
        "/v1/customers",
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
    # The tenant lands on the root server span, not only on a child span (RFC-003 §9.2).
    (server,) = [s for s in spans if s.name == "POST /v1/customers"]
    assert server.attributes is not None
    assert server.attributes["tenant_id"] == str(TEST_TENANT_ID)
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


# ── Worker: context, span and failure logs ────────────────────────────────────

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
    client: AsyncClient, db: AsyncSession, headers: dict[str, str] | None = None
) -> tuple[uuid.UUID, dict[str, Any], OutboxEvent]:
    cid = (await client.post("/v1/customers", json=CUSTOMER)).json()["id"]
    pid = (await client.post("/v1/products", json=PRODUCT)).json()["id"]
    created = await client.post(
        "/v1/applications", json={"customer_id": cid, "product_id": pid}, headers=headers
    )
    assert created.status_code == 202, created.text
    event = (await db.execute(select(OutboxEvent))).scalar_one()
    await db.commit()
    message = {"MessageId": "m-1", "Body": build_message_body(event)}
    return uuid.UUID(created.json()["id"]), message, event


@pytest.mark.asyncio
async def test_worker_span_and_logs_carry_the_message_context(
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
    monkeypatch.setattr(worker, "tracer", _local_tracer(exporter))
    captured_logs.clear()

    await process_message(message, async_sessionmaker(db_engine, expire_on_commit=False))

    (span,) = [s for s in exporter.get_finished_spans() if s.name == "worker.process_message"]
    assert span.attributes is not None
    assert span.attributes["correlation_id"] == str(event.id)
    assert span.attributes["request_id"] == rid  # ADR-012: ingress id reaches the worker
    assert span.attributes["tenant_id"] == str(TEST_TENANT_ID)
    assert span.attributes["message_id"] == "m-1"
    assert span.attributes["outcome"] == "APPROVED"
    (log,) = [e for e in captured_logs if e["event"] == "message_processed"]
    assert (log["correlation_id"], log["tenant_id"]) == (str(event.id), str(TEST_TENANT_ID))
    assert log["request_id"] == rid
    assert log["trace_id"] == format(span.context.trace_id, "032x")
    stored = await db_session.execute(
        select(Application.status)
        .where(Application.id == app_id)
        .execution_options(populate_existing=True)
    )
    assert stored.scalar_one() == "APPROVED"


@pytest.mark.asyncio
async def test_the_outbox_payload_carries_the_adopted_request_id_next_to_the_idempotency_key(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    rid = str(uuid.uuid4())

    _, _, event = await _application_message(client, db_session, {REQUEST_ID_HEADER: rid})

    assert event.payload["request_id"] == rid
    assert event.payload["correlation_id"] == str(event.id)  # a different identifier
    assert event.payload["request_id"] != event.payload["correlation_id"]


@pytest.mark.asyncio
async def test_without_a_header_the_payload_carries_a_generated_request_id(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    _, _, event = await _application_message(client, db_session)

    assert str(uuid.UUID(event.payload["request_id"])) == event.payload["request_id"]


@pytest.mark.asyncio
@pytest.mark.parametrize("supplied", [CPF_LIKE, "Maria da Silva", "x" * 300])
async def test_an_invalid_header_never_reaches_the_outbox_payload(
    client: AsyncClient, db_session: AsyncSession, supplied: str
) -> None:
    _, _, event = await _application_message(client, db_session, {REQUEST_ID_HEADER: supplied})

    assert supplied not in json.dumps(event.payload)
    assert str(uuid.UUID(event.payload["request_id"])) == event.payload["request_id"]


@pytest.mark.asyncio
@pytest.mark.parametrize("tampered", [CPF_LIKE, "Maria da Silva", 12345, None])
async def test_a_tampered_request_id_in_the_message_is_dropped_by_the_worker(
    client: AsyncClient,
    db_session: AsyncSession,
    db_engine: AsyncEngine,
    exporter: InMemorySpanExporter,
    captured_logs: list[dict[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
    tampered: object,
) -> None:
    _, message, _ = await _application_message(client, db_session)
    body = json.loads(message["Body"])
    body["payload"]["request_id"] = tampered
    monkeypatch.setattr(worker, "tracer", _local_tracer(exporter))
    captured_logs.clear()

    await process_message(
        {**message, "Body": json.dumps(body)}, async_sessionmaker(db_engine, expire_on_commit=False)
    )

    (span,) = exporter.get_finished_spans()
    assert span.attributes is not None
    assert "request_id" not in span.attributes
    (log,) = [e for e in captured_logs if e["event"] == "message_processed"]
    assert "request_id" not in log
    assert str(tampered) not in json.dumps([dict(span.attributes), captured_logs], default=str)


@pytest.mark.asyncio
async def test_a_message_from_before_adr_012_without_a_request_id_is_still_processed(
    client: AsyncClient,
    db_session: AsyncSession,
    db_engine: AsyncEngine,
    exporter: InMemorySpanExporter,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, message, _ = await _application_message(client, db_session)
    body = json.loads(message["Body"])
    del body["payload"]["request_id"]
    monkeypatch.setattr(worker, "tracer", _local_tracer(exporter))

    outcome = await process_message(
        {**message, "Body": json.dumps(body)}, async_sessionmaker(db_engine, expire_on_commit=False)
    )

    assert outcome.value == "APPROVED"
    (span,) = exporter.get_finished_spans()
    assert span.attributes is not None
    assert "request_id" not in span.attributes


@pytest.mark.asyncio
async def test_a_failing_message_is_logged_inside_its_span_with_full_context(
    client: AsyncClient,
    db_session: AsyncSession,
    db_engine: AsyncEngine,
    exporter: InMemorySpanExporter,
    captured_logs: list[dict[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, message, event = await _application_message(client, db_session)
    monkeypatch.setattr(worker, "tracer", _local_tracer(exporter))

    def boom(*args: object, **kwargs: object) -> object:
        raise RuntimeError("worker crashed while deciding")

    monkeypatch.setattr("finoffer.modules.application_workflow.processor.evaluate", boom)
    captured_logs.clear()
    with pytest.raises(RuntimeError):
        await process_message(message, async_sessionmaker(db_engine, expire_on_commit=False))

    (span,) = exporter.get_finished_spans()
    assert span.status.status_code == StatusCode.ERROR
    (log,) = [e for e in captured_logs if e["event"] == "message_processing_failed"]
    assert log["correlation_id"] == str(event.id)
    assert log["tenant_id"] == str(TEST_TENANT_ID)
    assert log["trace_id"] == format(span.context.trace_id, "032x")
    assert log["span_id"] == format(span.context.span_id, "016x")
    # The exception is rendered into the log, not left as a raw exc_info object.
    assert "RuntimeError" in log["exception"]
    assert "worker crashed while deciding" in log["exception"]
    assert "exc_info" not in log


@pytest.mark.asyncio
async def test_a_malformed_message_has_a_span_and_a_correlated_log(
    db_engine: AsyncEngine,
    exporter: InMemorySpanExporter,
    captured_logs: list[dict[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(worker, "tracer", _local_tracer(exporter))
    with pytest.raises(MalformedMessageError):
        await process_message(
            {"MessageId": "bad-1", "Body": "not json"},
            async_sessionmaker(db_engine, expire_on_commit=False),
        )

    (log,) = [e for e in captured_logs if e["event"] == "message_malformed"]
    assert log["message_id"] == "bad-1"
    (span,) = exporter.get_finished_spans()
    assert span.name == "worker.process_message"
    assert span.status.status_code == StatusCode.ERROR
    assert log["trace_id"] == format(span.context.trace_id, "032x")
    assert log["span_id"] == format(span.context.span_id, "016x")


@pytest.mark.asyncio
@pytest.mark.parametrize("bad", [CPF_LIKE, "Maria da Silva", "x" * 300])
async def test_invalid_message_identifiers_are_omitted_from_logs_and_spans(
    db_engine: AsyncEngine,
    exporter: InMemorySpanExporter,
    captured_logs: list[dict[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
    bad: str,
) -> None:
    monkeypatch.setattr(worker, "tracer", _local_tracer(exporter))
    body = {
        "correlation_id": bad,
        "tenant_id": bad,
        "event_type": "proposal_submitted",
        "payload": {"proposal_id": str(uuid.uuid4())},
    }

    with pytest.raises(MalformedMessageError):
        await process_message(
            {"MessageId": "m-bad", "Body": json.dumps(body)},
            async_sessionmaker(db_engine, expire_on_commit=False),
        )

    (span,) = exporter.get_finished_spans()
    assert span.attributes is not None
    assert not {"correlation_id", "tenant_id"} & set(span.attributes)
    failure = [e for e in captured_logs if e["event"] == "message_processing_failed"]
    assert failure
    assert not {"correlation_id", "tenant_id"} & set(failure[0])
    assert bad not in json.dumps([captured_logs, dict(span.attributes)], default=str)


# ── Outbox publisher span ─────────────────────────────────────────────────────


class _Sqs:
    def send_message(self, *, QueueUrl: str, MessageBody: str) -> object:  # noqa: N803
        return {}


async def _add_pending(db: AsyncSession, count: int) -> None:
    for _ in range(count):
        db.add(
            OutboxEvent(
                tenant_id=TEST_TENANT_ID,
                aggregate="application",
                event_type="proposal_submitted",
                payload={},
            )
        )
    await db.commit()


@pytest.mark.asyncio
async def test_each_publisher_round_has_a_span_with_batch_and_published_counts(
    db_engine: AsyncEngine,
    db_session: AsyncSession,
    exporter: InMemorySpanExporter,
    captured_logs: list[dict[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await _add_pending(db_session, 3)
    monkeypatch.setattr(outbox_publisher, "tracer", _local_tracer(exporter))
    rounds = iter([False, True])

    await run_outbox_publisher(
        async_sessionmaker(db_engine, expire_on_commit=False),
        _Sqs(),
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
    (log,) = [e for e in captured_logs if e["event"] == "outbox_published"]
    assert log["trace_id"] == format(span.context.trace_id, "032x")


@pytest.mark.asyncio
async def test_a_failing_publisher_round_is_logged_inside_an_errored_span(
    db_engine: AsyncEngine,
    exporter: InMemorySpanExporter,
    captured_logs: list[dict[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def broken(*args: object, **kwargs: object) -> int:
        raise RuntimeError("database unavailable")

    monkeypatch.setattr(outbox_publisher, "tracer", _local_tracer(exporter))
    monkeypatch.setattr(outbox_publisher, "publish_pending", broken)
    rounds = iter([False, True])

    await run_outbox_publisher(
        async_sessionmaker(db_engine, expire_on_commit=False),
        _Sqs(),
        "queue",
        0,
        2,
        lambda: next(rounds),
    )

    (span,) = exporter.get_finished_spans()
    assert span.status.status_code == StatusCode.ERROR
    (log,) = [e for e in captured_logs if e["event"] == "outbox_publisher_round_failed"]
    assert log["trace_id"] == format(span.context.trace_id, "032x")
    assert log["span_id"] == format(span.context.span_id, "016x")


@pytest.mark.asyncio
async def test_a_single_failed_send_marks_the_publish_span_even_though_the_round_continues(
    db_engine: AsyncEngine,
    db_session: AsyncSession,
    exporter: InMemorySpanExporter,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await _add_pending(db_session, 3)

    class FlakySqs:
        calls = 0

        def send_message(self, *, QueueUrl: str, MessageBody: str) -> object:  # noqa: N803
            FlakySqs.calls += 1
            if FlakySqs.calls == 2:
                raise RuntimeError("sqs throttled")
            return {}

    monkeypatch.setattr(outbox_publisher, "tracer", _local_tracer(exporter))
    rounds = iter([False, True])

    await run_outbox_publisher(
        async_sessionmaker(db_engine, expire_on_commit=False),
        FlakySqs(),
        "queue",
        0,
        10,
        lambda: next(rounds),
    )

    (span,) = exporter.get_finished_spans()
    assert span.status.status_code == StatusCode.ERROR
    assert span.attributes is not None
    assert span.attributes["published_count"] == 2
    assert span.attributes["failed_count"] == 1
    assert any(event.name == "exception" for event in span.events)
