"""
Async Worker — processa mensagens do SQS (propostas).

Entrypoint: python -m finoffer.worker
"""

import asyncio
import json
import logging
import signal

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
from finoffer.shared.outbox_publisher import run_outbox_publisher
from finoffer.shared.request_context import sanitize_request_id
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
    try:
        body = json.loads(message["Body"])
    except (KeyError, TypeError, json.JSONDecodeError) as exc:
        raise MalformedMessageError("message body is not valid JSON") from exc
    if not isinstance(body, dict):
        raise MalformedMessageError("message body must be a JSON object")

    payload = body.get("payload")
    request_id = payload.get("request_id") if isinstance(payload, dict) else None
    context = {
        "correlation_id": body.get("correlation_id"),
        "tenant_id": body.get("tenant_id"),
        # Set by the API at ingress; kept only if it is still a canonical UUID.
        "request_id": request_id
        if isinstance(request_id, str) and sanitize_request_id(request_id) == request_id
        else None,
    }
    context = {key: str(value) for key, value in context.items() if value}

    with (
        bound_contextvars(**context),
        tracer.start_as_current_span("worker.process_message") as span,
    ):
        span.set_attributes({**context, **_message_attributes(message)})
        outcome = await process_proposal_message(session_factory, body)
        span.set_attribute("outcome", outcome.value)
        logger.info("message_processed", message_id=message.get("MessageId"), outcome=outcome.value)
        return outcome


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
                    logger.exception("message_processing_failed", message_id=msg.get("MessageId"))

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
