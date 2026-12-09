"""Integration test: concurrent outbox publishers never send the same event twice."""

import asyncio
import json
import time
import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from finoffer.shared.outbox import OutboxEvent
from finoffer.shared.outbox_publisher import publish_pending
from tests.integration.conftest import TENANT_A_ID


class SlowSqs:
    """Holds each send long enough for the other publisher to run its SELECT."""

    def __init__(self) -> None:
        self.sent: list[str] = []

    def send_message(self, *, QueueUrl: str, MessageBody: str) -> object:  # noqa: N803
        time.sleep(0.05)
        self.sent.append(json.loads(MessageBody)["correlation_id"])
        return {}


@pytest.mark.asyncio
async def test_concurrent_publishers_do_not_duplicate_events(pg_engine: AsyncEngine) -> None:
    factory = async_sessionmaker(pg_engine, expire_on_commit=False)
    async with factory() as seed:
        for _ in range(5):
            seed.add(
                OutboxEvent(
                    tenant_id=TENANT_A_ID,
                    aggregate="application",
                    event_type="proposal_submitted",
                    payload={"proposal_id": str(uuid.uuid4())},
                )
            )
        await seed.commit()

    sqs = SlowSqs()

    async def one_publisher() -> int:
        async with factory() as session:
            count = await publish_pending(session, sqs, "queue", batch_size=10)
            await session.commit()
            return count

    counts = await asyncio.gather(one_publisher(), one_publisher())

    assert sum(counts) == 5
    assert len(sqs.sent) == 5
    assert len(set(sqs.sent)) == 5
