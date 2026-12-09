"""Integration test: two workers handling the same message make exactly one final transition."""

import asyncio
import uuid
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from finoffer.modules.application_workflow.models import Application
from finoffer.modules.application_workflow.processor import ProcessOutcome
from finoffer.modules.audit.models import AuditEvent
from finoffer.modules.customer.models import Customer
from finoffer.modules.product_catalog.models import Product
from finoffer.shared.outbox import OutboxEvent
from finoffer.shared.outbox_publisher import build_message_body
from finoffer.worker import process_message
from tests.integration.conftest import TENANT_A_ID


@pytest.mark.asyncio
async def test_concurrent_workers_make_a_single_final_transition(pg_engine: AsyncEngine) -> None:
    factory = async_sessionmaker(pg_engine, expire_on_commit=False)
    customer_id, product_id, application_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    async with factory() as seed:
        seed.add(
            Customer(
                id=customer_id,
                tenant_id=TENANT_A_ID,
                nome="Concorrente",
                cpf_hash="hashpgworker",
                score_credito=700,
                renda_mensal=Decimal("5000.00"),
                segmento="varejo",
                historico_produtos=[],
            )
        )
        seed.add(
            Product(
                id=product_id,
                tenant_id=TENANT_A_ID,
                nome="Produto",
                slug="produto-pg",
                tipo="credito_pessoal",
                eligibility_rules={},
            )
        )
        seed.add(
            Application(
                id=application_id,
                tenant_id=TENANT_A_ID,
                customer_id=customer_id,
                product_id=product_id,
                status="PENDING",
            )
        )
        event = OutboxEvent(
            tenant_id=TENANT_A_ID,
            aggregate="application",
            event_type="proposal_submitted",
            payload={"proposal_id": str(application_id)},
        )
        seed.add(event)
        await seed.flush()
        message = {"MessageId": "m", "Body": build_message_body(event)}
        await seed.commit()

    outcomes = await asyncio.gather(
        process_message(message, factory), process_message(message, factory)
    )

    assert sorted(o.value for o in outcomes) == sorted(
        [ProcessOutcome.APPROVED.value, ProcessOutcome.DUPLICATE.value]
    )
    async with factory() as check:
        status = (
            await check.execute(select(Application.status).where(Application.id == application_id))
        ).scalar_one()
    assert status == "APPROVED"
    # Concurrent duplicates must not duplicate the audit trail either.
    async with factory() as check:
        actions = (
            (
                await check.execute(
                    select(AuditEvent.action).where(AuditEvent.resource_id == application_id)
                )
            )
            .scalars()
            .all()
        )
    assert sorted(actions) == ["application.approved", "application.processing"]
