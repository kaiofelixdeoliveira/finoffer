"""
Async Worker — processa mensagens do SQS (propostas).

Entrypoint: python -m finoffer.worker
"""

import asyncio
import json
import logging
import signal
import time
import uuid

import structlog
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from structlog.contextvars import bound_contextvars

from finoffer.config import settings
from finoffer.database import AsyncSessionFactory
from finoffer.modules.application_workflow.processor import (
    MalformedMessageError,
    ProcessOutcome,
    process_proposal_message,
)
from finoffer.shared import metrics
from finoffer.shared.outbox_publisher import run_outbox_publisher
from finoffer.shared.request_context import valid_request_id
from finoffer.shared.structured_logging import configure_logging
from finoffer.shared.telemetry import setup_telemetry, tracer

logger = structlog.get_logger(__name__)

_shutdown = False


def _handle_signal(signum: int, frame: object) -> None:
    global _shutdown
    logger.info("shutdown_signal_received", signal=signum)
    _shutdown = True


async def process_message(
    message: dict,  # type: ignore[type-arg]
    session_factory: async_sessionmaker[AsyncSession] = AsyncSessionFactory,
) -> ProcessOutcome:
    """Process a single SQS message. Idempotent: redelivery never repeats a transition."""
    message_id = message.get("MessageId")
    # The span opens before the message is parsed, so even a malformed delivery has a span
    # and its logs carry trace_id and span_id.
    with tracer.start_as_current_span("worker.process_message") as span:
        span.set_attributes(_message_attributes(message))
        body = _parse_body(message)

        # Bound to logs and spans only if they are real UUIDs: an arbitrary value in a
        # malformed message must not reach telemetry. Invalid values are simply omitted.
        context = {
            key: value
            for key in ("correlation_id", "tenant_id")
            if (value := _uuid_or_none(body.get(key)))
        }
        # ADR-012: set by the API at ingress. Kept only if it is still a canonical UUID.
        payload = body.get("payload")
        if isinstance(payload, dict) and (rid := valid_request_id(payload.get("request_id"))):
            context["request_id"] = rid
        span.set_attributes(context)

        with bound_contextvars(**context):
            started = time.perf_counter()
            try:
                outcome = await process_proposal_message(session_factory, body)
            except Exception:
                metrics.app_metrics.messages_failed.add(1)
                # Logged here, inside the scope, so the failure carries correlation_id,
                # tenant_id, trace_id and span_id. The poller only decides what to do next.
                logger.exception("message_processing_failed", message_id=message_id)
                raise
            _record_outcome(outcome, context.get("tenant_id"), time.perf_counter() - started)
            span.set_attribute("outcome", outcome.value)
            logger.info("message_processed", message_id=message_id, outcome=outcome.value)
            return outcome


def _parse_body(message: dict) -> dict:  # type: ignore[type-arg]
    try:
        body = json.loads(message["Body"])
    except (KeyError, TypeError, json.JSONDecodeError) as exc:
        logger.warning("message_malformed", message_id=message.get("MessageId"))
        metrics.app_metrics.messages_failed.add(1)
        raise MalformedMessageError("message body is not valid JSON") from exc
    if not isinstance(body, dict):
        logger.warning("message_malformed", message_id=message.get("MessageId"))
        metrics.app_metrics.messages_failed.add(1)
        raise MalformedMessageError("message body must be a JSON object")
    return body


def _record_outcome(outcome: ProcessOutcome, tenant_id: str | None, seconds: float) -> None:
    metrics.app_metrics.messages_processed.add(1, {"outcome": outcome.value})
    if outcome in (ProcessOutcome.APPROVED, ProcessOutcome.REJECTED):
        attributes = {"outcome": outcome.value, **({"tenant_id": tenant_id} if tenant_id else {})}
        metrics.app_metrics.proposals_processed.add(1, attributes)
        metrics.app_metrics.proposal_processing_seconds.record(seconds, attributes)


def _uuid_or_none(value: object) -> str | None:
    try:
        return str(uuid.UUID(str(value)))
    except ValueError:
        return None


def _message_attributes(message: dict) -> dict[str, str]:  # type: ignore[type-arg]
    message_id = message.get("MessageId")
    return {"message_id": str(message_id)} if message_id else {}


async def poll_sqs() -> None:
    """Poll SQS for messages and process them."""
    import boto3

    sqs = boto3.client(
        "sqs",
        region_name=settings.aws_region,
        endpoint_url=settings.aws_endpoint_url,
    )

    logger.info("worker_started", queue=settings.sqs_proposal_queue_url)

    while not _shutdown:
        try:
            # boto3 is blocking: run it in a thread so the event loop (and the
            # outbox publisher sharing it) is not stalled by the 20s long poll.
            response = await asyncio.to_thread(
                sqs.receive_message,
                QueueUrl=settings.sqs_proposal_queue_url,
                MaxNumberOfMessages=10,
                WaitTimeSeconds=20,  # long polling
            )
            messages = response.get("Messages", [])

            for msg in messages:
                try:
                    await process_message(msg)
                    await asyncio.to_thread(
                        sqs.delete_message,
                        QueueUrl=settings.sqs_proposal_queue_url,
                        ReceiptHandle=msg["ReceiptHandle"],
                    )
                except Exception:
                    # The failure was already logged with its full context in process_message.
                    logger.warning("message_left_on_queue", message_id=msg.get("MessageId"))

        except Exception:
            logger.exception("sqs_poll_failed")
            await asyncio.sleep(5)


async def main() -> None:
    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)
    configure_logging()
    provider = setup_telemetry(service_name=f"{settings.otel_service_name}-worker")

    if not settings.sqs_proposal_queue_url:
        logger.warning("sqs_queue_not_configured_running_in_noop_mode")
        while not _shutdown:
            await asyncio.sleep(1)
        if provider is not None:
            provider.shutdown()
        return

    import boto3

    publisher_sqs = boto3.client(
        "sqs",
        region_name=settings.aws_region,
        endpoint_url=settings.aws_endpoint_url,
    )
    # The publisher shares the process with the consumer (RFC-004). It starts only now
    # that process_message really handles messages; before, the poller would have
    # deleted every published event without processing it.
    await asyncio.gather(
        poll_sqs(),
        run_outbox_publisher(
            AsyncSessionFactory,
            publisher_sqs,
            settings.sqs_proposal_queue_url,
            settings.outbox_poll_interval_seconds,
            settings.outbox_batch_size,
            lambda: _shutdown,
        ),
    )
    if provider is not None:
        provider.shutdown()
    logger.info("worker_stopped")


if __name__ == "__main__":
    logging.basicConfig(level=settings.log_level)
    asyncio.run(main())
