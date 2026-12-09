"""
Async Worker — processa mensagens do SQS (propostas).

Entrypoint: python -m finoffer.worker
"""

import asyncio
import logging
import signal

import structlog

from finoffer.config import settings
from finoffer.database import AsyncSessionFactory
from finoffer.shared.outbox_publisher import run_outbox_publisher

logger = structlog.get_logger(__name__)

_shutdown = False


def _handle_signal(signum: int, frame: object) -> None:
    global _shutdown
    logger.info("shutdown_signal_received", signal=signum)
    _shutdown = True


async def process_message(message: dict) -> None:  # type: ignore[type-arg]
    """Process a single SQS message. Must be idempotent."""
    # TODO: implement proposal processing
    # 1. Extract correlation_id
    # 2. Check idempotency
    # 3. Update application status to PROCESSING
    # 4. Run business logic
    # 5. Update status to APPROVED / REJECTED
    # 6. Write audit event
    logger.info("message_received", message_id=message.get("MessageId"))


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

    sqs = boto3.client(
        "sqs",
        region_name=settings.aws_region,
        endpoint_url=settings.aws_endpoint_url,
    )
    await asyncio.gather(
        poll_sqs(),
        run_outbox_publisher(
            AsyncSessionFactory,
            sqs,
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
