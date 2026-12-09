"""Unit tests for APP-02 — Outbox publisher."""

import json
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from finoffer.shared.outbox import OutboxEvent, OutboxStatus
from finoffer.shared.outbox_publisher import publish_pending, run_outbox_publisher
from tests.conftest import OTHER_TENANT_ID, TEST_TENANT_ID

QUEUE = "https://sqs.example/queue"
BASE_TIME = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)


class FakeSqs:
    def __init__(self, fail_on: set[int] | None = None) -> None:
        self.fail_on = fail_on or set()
        self.calls = 0
        self.sent: list[dict] = []

    def send_message(self, *, QueueUrl: str, MessageBody: str) -> object:  # noqa: N803
        self.calls += 1
        if self.calls in self.fail_on:
            raise RuntimeError("sqs unavailable")
        self.sent.append({"queue": QueueUrl, "body": json.loads(MessageBody)})
        return {}


async def _add_event(
    db: AsyncSession,
    minutes: int = 0,
    tenant_id: uuid.UUID = TEST_TENANT_ID,
    status: OutboxStatus = OutboxStatus.PENDING,
) -> OutboxEvent:
    event = OutboxEvent(
        tenant_id=tenant_id,
        aggregate="application",
        event_type="proposal_submitted",
        payload={"proposal_id": str(uuid.uuid4())},
        status=status.value,
        created_at=BASE_TIME + timedelta(minutes=minutes),
    )
    db.add(event)
    await db.flush()
    return event


@pytest.mark.asyncio
async def test_publishes_pending_event_and_marks_published(db_session: AsyncSession) -> None:
    event = await _add_event(db_session)
    sqs = FakeSqs()

    count = await publish_pending(db_session, sqs, QUEUE, batch_size=10)

    assert count == 1
    assert event.status == "PUBLISHED"
    assert event.published_at is not None
    assert sqs.sent[0]["queue"] == QUEUE
    body = sqs.sent[0]["body"]
    assert body["correlation_id"] == str(event.id)
    assert body["tenant_id"] == str(TEST_TENANT_ID)
    assert body["event_type"] == "proposal_submitted"
    assert body["payload"] == event.payload


@pytest.mark.asyncio
async def test_failed_send_keeps_event_pending(db_session: AsyncSession) -> None:
    event = await _add_event(db_session)
    sqs = FakeSqs(fail_on={1})

    count = await publish_pending(db_session, sqs, QUEUE, batch_size=10)

    assert count == 0
    assert event.status == "PENDING"
    assert event.published_at is None


@pytest.mark.asyncio
async def test_failure_does_not_stop_the_rest_of_the_batch(db_session: AsyncSession) -> None:
    first = await _add_event(db_session, minutes=0)
    second = await _add_event(db_session, minutes=1)
    sqs = FakeSqs(fail_on={1})

    count = await publish_pending(db_session, sqs, QUEUE, batch_size=10)

    assert count == 1
    assert first.status == "PENDING"
    assert second.status == "PUBLISHED"


@pytest.mark.asyncio
async def test_batch_size_limits_events_oldest_first(db_session: AsyncSession) -> None:
    events = [await _add_event(db_session, minutes=m) for m in range(5)]
    sqs = FakeSqs()

    count = await publish_pending(db_session, sqs, QUEUE, batch_size=2)

    assert count == 2
    assert [e.status for e in events] == ["PUBLISHED", "PUBLISHED", "PENDING", "PENDING", "PENDING"]
    assert [m["body"]["correlation_id"] for m in sqs.sent] == [str(events[0].id), str(events[1].id)]


@pytest.mark.asyncio
async def test_already_published_events_are_not_resent(db_session: AsyncSession) -> None:
    await _add_event(db_session, status=OutboxStatus.PUBLISHED)
    sqs = FakeSqs()

    count = await publish_pending(db_session, sqs, QUEUE, batch_size=10)

    assert count == 0
    assert sqs.calls == 0


@pytest.mark.asyncio
async def test_no_queue_configured_does_nothing(db_session: AsyncSession) -> None:
    event = await _add_event(db_session)
    sqs = FakeSqs()

    count = await publish_pending(db_session, sqs, "", batch_size=10)

    assert count == 0
    assert sqs.calls == 0
    assert event.status == "PENDING"


@pytest.mark.asyncio
async def test_publishes_events_of_every_tenant_with_their_own_tenant_id(
    db_session: AsyncSession,
) -> None:
    await _add_event(db_session, minutes=0, tenant_id=TEST_TENANT_ID)
    await _add_event(db_session, minutes=1, tenant_id=OTHER_TENANT_ID)
    sqs = FakeSqs()

    count = await publish_pending(db_session, sqs, QUEUE, batch_size=10)

    assert count == 2
    assert [m["body"]["tenant_id"] for m in sqs.sent] == [
        str(TEST_TENANT_ID),
        str(OTHER_TENANT_ID),
    ]


@pytest.mark.asyncio
async def test_run_loop_publishes_and_stops_when_asked(
    db_engine: AsyncEngine, db_session: AsyncSession
) -> None:
    event = await _add_event(db_session)
    await db_session.commit()
    sqs = FakeSqs()
    factory = async_sessionmaker(db_engine, expire_on_commit=False)
    rounds = {"n": 0}

    def should_stop() -> bool:
        rounds["n"] += 1
        return rounds["n"] > 1  # run exactly one round

    await run_outbox_publisher(factory, sqs, QUEUE, 0, 10, should_stop)

    assert len(sqs.sent) == 1
    stored = (
        await db_session.execute(
            select(OutboxEvent)
            .where(OutboxEvent.id == event.id)
            .execution_options(populate_existing=True)
        )
    ).scalar_one()
    assert stored.status == "PUBLISHED"


@pytest.mark.asyncio
async def test_non_positive_batch_size_is_rejected(db_session: AsyncSession) -> None:
    await _add_event(db_session)

    with pytest.raises(ValueError, match="batch_size"):
        await publish_pending(db_session, FakeSqs(), QUEUE, batch_size=0)


@pytest.mark.parametrize("field", ["outbox_batch_size", "outbox_poll_interval_seconds"])
def test_settings_reject_non_positive_outbox_values(field: str) -> None:
    from pydantic import ValidationError

    from finoffer.config import Settings

    with pytest.raises(ValidationError):
        Settings(**{field: 0})
