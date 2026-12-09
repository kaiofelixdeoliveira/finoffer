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

from finoffer.config import settings
from finoffer.database import AsyncSessionFactory
from finoffer.modules.application_workflow.processor import (
    MalformedMessageError,
    ProcessOutcome,
    process_proposal_message,
)
from finoffer.shared.outbox_publisher import run_outbox_publisher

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

    outcome = await process_proposal_message(session_factory, body)
    logger.info("message_processed", message_id=message.get("MessageId"), outcome=outcome.value)
    return outcome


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

    if not settings.sqs_proposal_queue_url:
        logger.warning("sqs_queue_not_configured_running_in_noop_mode")
        while not _shutdown:
            await asyncio.sleep(1)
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
    logger.info("worker_stopped")


if __name__ == "__main__":
    logging.basicConfig(level=settings.log_level)
    asyncio.run(main())
