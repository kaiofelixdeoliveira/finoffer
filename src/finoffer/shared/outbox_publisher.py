"""
Outbox publisher (ADR-007, RFC-004).

Reads PENDING outbox events and publishes them to SQS. Delivery is at-least-once:
a crash between the send and the commit re-sends the event, and the worker
deduplicates by ``correlation_id``.
"""

import asyncio
import json
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Protocol

import structlog
from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from finoffer.shared import metrics
from finoffer.shared.outbox import OutboxEvent, OutboxStatus
from finoffer.shared.telemetry import tracer

logger = structlog.get_logger(__name__)


class SqsSender(Protocol):
    def send_message(self, *, QueueUrl: str, MessageBody: str) -> object: ...


def build_message_body(event: OutboxEvent) -> str:
    """SQS message body. ``correlation_id`` is the outbox row id."""
    return json.dumps(
        {
            "correlation_id": str(event.id),
            "tenant_id": str(event.tenant_id),
            "aggregate": event.aggregate,
            "event_type": event.event_type,
            "payload": event.payload,
        }
    )


async def publish_pending(
    session: AsyncSession,
    sqs: SqsSender,
    queue_url: str,
    batch_size: int,
) -> int:
    """Publish up to ``batch_size`` pending events, oldest first.

    Returns how many were published. A failed send leaves that event PENDING for the
    next round and does not stop the rest of the batch. The caller commits.
    """
    if batch_size < 1:
        raise ValueError("batch_size must be positive")
    if not queue_url:
        return 0

    result = await session.execute(
        select(OutboxEvent)
        .where(OutboxEvent.status == OutboxStatus.PENDING.value)
        .order_by(OutboxEvent.created_at)
        .limit(batch_size)
        .with_for_update(skip_locked=True)
    )
    published = 0
    failed = 0
    for event in result.scalars().all():
        try:
            await asyncio.to_thread(
                sqs.send_message,
                QueueUrl=queue_url,
                MessageBody=build_message_body(event),
            )
        except Exception as exc:
            logger.exception("outbox_publish_failed", event_id=str(event.id))
            # The round carries on, but its span must not be exported as a clean success.
            span = trace.get_current_span()
            span.record_exception(exc)
            span.set_status(Status(StatusCode.ERROR))
            failed += 1
            continue
        event.status = OutboxStatus.PUBLISHED.value
        event.published_at = datetime.now(UTC)
        published += 1
    if failed:
        trace.get_current_span().set_attribute("failed_count", failed)
    return published


async def outbox_lag(session: AsyncSession) -> tuple[int, float]:
    """How many events are still pending and how old the oldest is, in seconds."""
    row = (
        await session.execute(
            select(func.count(), func.min(OutboxEvent.created_at)).where(
                OutboxEvent.status == OutboxStatus.PENDING.value
            )
        )
    ).one()
    pending, oldest = int(row[0]), row[1]
    if oldest is None:
        return 0, 0.0
    if oldest.tzinfo is None:
        oldest = oldest.replace(tzinfo=UTC)
    return pending, max(0.0, (datetime.now(UTC) - oldest).total_seconds())


async def run_outbox_publisher(
    session_factory: async_sessionmaker[AsyncSession],
    sqs: SqsSender,
    queue_url: str,
    interval_seconds: float,
    batch_size: int,
    should_stop: Callable[[], bool],
) -> None:
    while not should_stop():
        with tracer.start_as_current_span("outbox.publish") as span:
            try:
                async with session_factory() as session:
                    count = await publish_pending(session, sqs, queue_url, batch_size)
                    await session.commit()
                    pending, oldest_age = await outbox_lag(session)
                metrics.app_metrics.outbox_events_published.add(count)
                metrics.app_metrics.set_outbox_lag(pending, oldest_age)
                span.set_attribute("batch_size", batch_size)
                span.set_attribute("published_count", count)
                if count:
                    logger.info("outbox_published", count=count)
            except Exception as exc:
                # Handled inside the span so the log carries trace_id and span_id.
                span.record_exception(exc)
                span.set_status(Status(StatusCode.ERROR))
                logger.exception("outbox_publisher_round_failed")
        await asyncio.sleep(interval_seconds)
