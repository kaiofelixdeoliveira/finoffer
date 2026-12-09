"""Unit tests for AUD-04 — operational and business metrics."""

import json
import uuid
from collections import defaultdict
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from sqlalchemy import create_engine, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker
from sqlalchemy.pool import QueuePool

from finoffer.config import settings
from finoffer.main import app as real_app
from finoffer.modules.application_workflow import processor
from finoffer.modules.application_workflow.processor import MalformedMessageError
from finoffer.shared import metrics, telemetry
from finoffer.shared.metrics import AppMetrics
from finoffer.shared.outbox import OutboxEvent
from finoffer.shared.outbox_publisher import build_message_body, run_outbox_publisher
from finoffer.worker import process_message
from tests.conftest import OTHER_TENANT_ID, TEST_TENANT_ID

Points = dict[str, list[tuple[dict[str, Any], float]]]


def _read(reader: InMemoryMetricReader) -> Points:
    out: Points = defaultdict(list)
    data = reader.get_metrics_data()
    if data is None:
        return out
    for resource in data.resource_metrics:
        for scope in resource.scope_metrics:
            for metric in scope.metrics:
                for point in metric.data.data_points:
                    value = point.value if hasattr(point, "value") else point.count
                    out[metric.name].append((dict(point.attributes or {}), float(value)))
    return out


def _total(points: Points, name: str, **attributes: Any) -> float:
    return sum(
        value
        for attrs, value in points.get(name, [])
        if all(attrs.get(k) == v for k, v in attributes.items())
    )


@pytest.fixture
def reader(monkeypatch: pytest.MonkeyPatch) -> InMemoryMetricReader:
    """Route the application's own metrics into an in-memory reader for one test."""
    reader = InMemoryMetricReader()
    provider = MeterProvider(metric_readers=[reader])
    monkeypatch.setattr(metrics, "app_metrics", AppMetrics(provider.get_meter("test")))
    return reader


@pytest.fixture
def telemetry_on(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(settings, "otel_enabled", True)
    monkeypatch.setattr(metrics, "app_metrics", metrics.app_metrics)  # restored on teardown
    real_app.middleware_stack = None  # see test_observability: instrument before first request
    yield
    SQLAlchemyInstrumentor().uninstrument()
    FastAPIInstrumentor.uninstrument_app(real_app)
    real_app.middleware_stack = None


# ── Flag off ──────────────────────────────────────────────────────────────────


def test_with_the_flag_off_the_noop_metrics_stay_in_place_and_recording_is_safe(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "otel_enabled", False)
    before = metrics.app_metrics

    assert telemetry.setup_telemetry(real_app) is None
    assert metrics.app_metrics is before

    m = metrics.app_metrics
    m.proposals_requested.add(1)
    m.proposals_processed.add(1, {"outcome": "APPROVED"})
    m.proposal_processing_seconds.record(0.1)
    m.recommendation_requests.add(1)
    m.offers_served.add(3)
    m.messages_processed.add(1)
    m.messages_failed.add(1)
    m.outbox_events_published.add(1)
    m.set_outbox_lag(5, 12.0)


# ── HTTP and DB pool: from the instrumentations ───────────────────────────────


@pytest.mark.asyncio
async def test_http_rate_errors_and_latency_come_from_the_fastapi_instrumentation(
    telemetry_on: None, client: AsyncClient
) -> None:
    metric_reader = InMemoryMetricReader()
    assert telemetry.setup_telemetry(real_app, metric_reader=metric_reader) is not None

    assert (await client.get("/health")).status_code == 200
    assert (await client.get("/v1/does-not-exist")).status_code == 404
    async with AsyncClient(transport=ASGITransport(app=real_app), base_url="http://t") as anon:
        assert (await anon.post("/v1/applications", json={})).status_code == 401

    points = _read(metric_reader)
    for status in (200, 404, 401):
        assert _total(points, "http.server.duration", **{"http.status_code": status}) == 1


@pytest.mark.asyncio
async def test_server_errors_are_counted_as_5xx(reader: InMemoryMetricReader) -> None:
    probe = FastAPI()

    @probe.get("/ok")
    async def ok() -> dict[str, str]:
        return {}

    @probe.get("/boom")
    async def boom() -> dict[str, str]:
        raise RuntimeError("unexpected")

    @probe.get("/bad")
    async def bad() -> dict[str, str]:
        raise HTTPException(status_code=422)

    http_reader = InMemoryMetricReader()
    FastAPIInstrumentor.instrument_app(
        probe, meter_provider=MeterProvider(metric_readers=[http_reader])
    )
    try:
        transport = ASGITransport(app=probe, raise_app_exceptions=False)
        async with AsyncClient(transport=transport, base_url="http://t") as c:
            for path in ("/ok", "/bad", "/boom"):
                await c.get(path)
    finally:
        FastAPIInstrumentor.uninstrument_app(probe)

    points = _read(http_reader)
    assert _total(points, "http.server.duration", **{"http.status_code": 500}) == 1
    assert _total(points, "http.server.duration", **{"http.status_code": 422}) == 1


def test_db_pool_connections_come_from_the_sqlalchemy_instrumentation(
    telemetry_on: None, tmp_path: Path
) -> None:
    from sqlalchemy import text

    engine = create_engine(f"sqlite:///{tmp_path}/pool.db", poolclass=QueuePool, pool_size=2)
    metric_reader = InMemoryMetricReader()
    assert telemetry.setup_telemetry(metric_reader=metric_reader, engine=engine) is not None

    with engine.connect() as connection:
        connection.execute(text("select 1"))
        points = _read(metric_reader)

    assert (
        _total(points, "db.client.connection.count", **{"db.client.connection.state": "used"}) == 1
    )


# ── Worker ────────────────────────────────────────────────────────────────────

CUSTOMER = {
    "nome": "Beatriz Moreira",
    "cpf_hash": "hashmet001",
    "score_credito": 700,
    "renda_mensal": "5000.00",
    "segmento": "varejo",
    "historico_produtos": [],
}
OPEN_PRODUCT = {
    "nome": "Crédito Medido",
    "slug": "credito-medido",
    "tipo": "credito_pessoal",
    "eligibility_rules": {},
}
RESTRICTED_PRODUCT = {
    **OPEN_PRODUCT,
    "slug": "credito-medido-r",
    "eligibility_rules": {"score_minimo": 900},
}


async def _application(
    client: AsyncClient, db: AsyncSession, product: dict[str, Any]
) -> dict[str, Any]:
    cid = (await client.post("/v1/customers", json=CUSTOMER)).json()["id"]
    pid = (await client.post("/v1/products", json=product)).json()["id"]
    created = await client.post("/v1/applications", json={"customer_id": cid, "product_id": pid})
    assert created.status_code == 202, created.text
    event = (await db.execute(select(OutboxEvent))).scalar_one()
    await db.commit()
    return {"MessageId": "m-1", "Body": build_message_body(event)}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("product", "outcome"), [(OPEN_PRODUCT, "APPROVED"), (RESTRICTED_PRODUCT, "REJECTED")]
)
async def test_worker_counts_the_outcome_and_times_the_processing(
    client: AsyncClient,
    db_session: AsyncSession,
    db_engine: AsyncEngine,
    reader: InMemoryMetricReader,
    product: dict[str, Any],
    outcome: str,
) -> None:
    message = await _application(client, db_session, product)

    await process_message(message, async_sessionmaker(db_engine, expire_on_commit=False))

    points = _read(reader)
    tenant = {"tenant_id": str(TEST_TENANT_ID)}
    assert _total(points, "finoffer.worker.messages.processed", outcome=outcome) == 1
    assert _total(points, "finoffer.proposals.processed", outcome=outcome, **tenant) == 1
    assert _total(points, "finoffer.proposals.processing.duration", outcome=outcome) == 1
    assert _total(points, "finoffer.worker.messages.failed") == 0


@pytest.mark.asyncio
async def test_a_duplicate_message_counts_as_processed_but_not_as_a_new_proposal(
    client: AsyncClient,
    db_session: AsyncSession,
    db_engine: AsyncEngine,
    reader: InMemoryMetricReader,
) -> None:
    message = await _application(client, db_session, OPEN_PRODUCT)
    factory = async_sessionmaker(db_engine, expire_on_commit=False)

    await process_message(message, factory)
    await process_message(message, factory)

    points = _read(reader)
    assert _total(points, "finoffer.worker.messages.processed", outcome="APPROVED") == 1
    assert _total(points, "finoffer.worker.messages.processed", outcome="DUPLICATE") == 1
    assert _total(points, "finoffer.proposals.processed") == 1


@pytest.mark.asyncio
async def test_a_failing_message_counts_as_failed_and_not_as_processed(
    client: AsyncClient,
    db_session: AsyncSession,
    db_engine: AsyncEngine,
    reader: InMemoryMetricReader,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    message = await _application(client, db_session, OPEN_PRODUCT)

    def boom(*args: object, **kwargs: object) -> object:
        raise RuntimeError("worker crashed while deciding")

    monkeypatch.setattr(processor, "evaluate", boom)
    with pytest.raises(RuntimeError):
        await process_message(message, async_sessionmaker(db_engine, expire_on_commit=False))

    points = _read(reader)
    assert _total(points, "finoffer.worker.messages.failed") == 1
    assert _total(points, "finoffer.worker.messages.processed") == 0
    assert _total(points, "finoffer.proposals.processed") == 0


@pytest.mark.asyncio
async def test_a_malformed_message_counts_as_failed(
    db_engine: AsyncEngine, reader: InMemoryMetricReader
) -> None:
    with pytest.raises(MalformedMessageError):
        await process_message(
            {"MessageId": "bad", "Body": "not json"},
            async_sessionmaker(db_engine, expire_on_commit=False),
        )

    assert _total(_read(reader), "finoffer.worker.messages.failed") == 1


# ── Proposals requested ───────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_a_proposal_request_is_counted_per_tenant_and_a_rejected_one_is_not(
    client: AsyncClient, reader: InMemoryMetricReader
) -> None:
    cid = (await client.post("/v1/customers", json=CUSTOMER)).json()["id"]
    pid = (await client.post("/v1/products", json=OPEN_PRODUCT)).json()["id"]

    ok = await client.post("/v1/applications", json={"customer_id": cid, "product_id": pid})
    missing = await client.post(
        "/v1/applications", json={"customer_id": cid, "product_id": str(uuid.uuid4())}
    )

    assert (ok.status_code, missing.status_code) == (202, 404)
    points = _read(reader)
    assert _total(points, "finoffer.proposals.requested", tenant_id=str(TEST_TENANT_ID)) == 1
    assert _total(points, "finoffer.proposals.requested") == 1


# ── Outbox ────────────────────────────────────────────────────────────────────


class _Sqs:
    def send_message(self, *, QueueUrl: str, MessageBody: str) -> object:  # noqa: N803
        return {}


@pytest.mark.asyncio
async def test_outbox_published_pending_and_oldest_age_follow_each_round(
    db_engine: AsyncEngine, db_session: AsyncSession, reader: InMemoryMetricReader
) -> None:
    now = datetime.now(UTC)
    for seconds_old in (300, 200, 100):
        db_session.add(
            OutboxEvent(
                tenant_id=TEST_TENANT_ID,
                aggregate="application",
                event_type="proposal_submitted",
                payload={},
                created_at=now - timedelta(seconds=seconds_old),
            )
        )
    await db_session.commit()
    factory = async_sessionmaker(db_engine, expire_on_commit=False)

    rounds = iter([False, True])
    await run_outbox_publisher(factory, _Sqs(), "queue", 0, 2, lambda: next(rounds))

    points = _read(reader)
    assert _total(points, "finoffer.outbox.events.published") == 2
    assert _total(points, "finoffer.outbox.events.pending") == 1
    assert _total(points, "finoffer.outbox.oldest_pending.age") >= 99

    rounds = iter([False, True])
    await run_outbox_publisher(factory, _Sqs(), "queue", 0, 2, lambda: next(rounds))

    points = _read(reader)
    assert _total(points, "finoffer.outbox.events.published") == 3
    assert _total(points, "finoffer.outbox.events.pending") == 0
    assert _total(points, "finoffer.outbox.oldest_pending.age") == 0


# ── Recommendation ────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_offers_served_sums_the_offers_returned_and_an_empty_response_adds_zero(
    client: AsyncClient, reader: InMemoryMetricReader
) -> None:
    rich = (await client.post("/v1/customers", json=CUSTOMER)).json()["id"]
    poor = (
        await client.post(
            "/v1/customers", json={**CUSTOMER, "cpf_hash": "hashmet002", "score_credito": 100}
        )
    ).json()["id"]
    for slug in ("a", "b", "c"):
        product = {**OPEN_PRODUCT, "slug": f"p-{slug}", "eligibility_rules": {"score_minimo": 500}}
        assert (await client.post("/v1/products", json=product)).status_code == 201

    three = await client.get(f"/v1/offers?customer_id={rich}")
    none = await client.get(f"/v1/offers?customer_id={poor}")

    assert (len(three.json()["offers"]), len(none.json()["offers"])) == (3, 0)
    points = _read(reader)
    assert _total(points, "finoffer.offers.served") == 3
    assert _total(points, "finoffer.recommendations.requests") == 2


# ── No personal data in any label ─────────────────────────────────────────────


@pytest.mark.asyncio
async def test_metric_labels_hold_no_personal_data(
    client: AsyncClient,
    db_session: AsyncSession,
    db_engine: AsyncEngine,
    reader: InMemoryMetricReader,
) -> None:
    message = await _application(client, db_session, OPEN_PRODUCT)
    await process_message(message, async_sessionmaker(db_engine, expire_on_commit=False))
    cid = (await client.get("/v1/customers")).json()["items"][0]["id"]
    await client.get(f"/v1/offers?customer_id={cid}")

    points = _read(reader)
    keys = {key for series in points.values() for attrs, _ in series for key in attrs}
    assert keys <= {"tenant_id", "outcome"}
    blob = json.dumps(points, default=str)
    for personal in (CUSTOMER["nome"], CUSTOMER["cpf_hash"], "5000", str(OTHER_TENANT_ID)):
        assert personal not in blob
