"""
Proposal processing (FR-10, RFC-004).

Decision rule: the worker re-evaluates eligibility with the deterministic engine.
Eligible -> APPROVED, not eligible -> REJECTED. No LLM is involved.

Idempotency without a side table: the application status is the state machine.
  1. Claim (txn 1):  PENDING | PROCESSING -> PROCESSING, conditional UPDATE.
  2. Decide (txn 2): PROCESSING -> APPROVED | REJECTED, conditional UPDATE.
A redelivery after a crash between the two finds PROCESSING and resumes. A redelivery
after the final transition matches no row and is discarded without error.
"""

import uuid
from enum import StrEnum
from typing import Any

import structlog
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from finoffer.modules.application_workflow.models import Application, ApplicationStatus
from finoffer.modules.application_workflow.service import EVENT_SUBMITTED
from finoffer.modules.customer.service import get_customer
from finoffer.modules.eligibility.engine import evaluate
from finoffer.modules.product_catalog.schemas import EligibilityRules
from finoffer.modules.product_catalog.service import get_product

logger = structlog.get_logger(__name__)


class ProcessOutcome(StrEnum):
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    DUPLICATE = "DUPLICATE"
    NOT_FOUND = "NOT_FOUND"
    IGNORED = "IGNORED"


class MalformedMessageError(ValueError):
    """The message cannot be parsed. It is left on the queue so SQS redrives it to the DLQ."""


async def _claim(session: AsyncSession, application_id: uuid.UUID, tenant_id: uuid.UUID) -> bool:
    result = await session.execute(
        update(Application)
        .where(
            Application.id == application_id,
            Application.tenant_id == tenant_id,
            Application.status.in_(
                [ApplicationStatus.PENDING.value, ApplicationStatus.PROCESSING.value]
            ),
        )
        .values(status=ApplicationStatus.PROCESSING.value)
        .returning(Application.id)
    )
    claimed = result.first() is not None
    await session.commit()
    return claimed


async def _decide(
    session: AsyncSession, application_id: uuid.UUID, tenant_id: uuid.UUID
) -> ProcessOutcome:
    application = (
        await session.execute(
            select(Application).where(
                Application.id == application_id, Application.tenant_id == tenant_id
            )
        )
    ).scalar_one()

    customer = await get_customer(session, application.customer_id, tenant_id)
    product = await get_product(session, application.product_id, tenant_id)

    if customer is None or product is None:
        final = ApplicationStatus.REJECTED
    else:
        rules = EligibilityRules.model_validate(product.eligibility_rules or {})
        evaluation = evaluate(customer, rules, application.customer_id, application.product_id)
        final = ApplicationStatus.APPROVED if evaluation.eligible else ApplicationStatus.REJECTED

    result = await session.execute(
        update(Application)
        .where(
            Application.id == application_id,
            Application.tenant_id == tenant_id,
            Application.status == ApplicationStatus.PROCESSING.value,
        )
        .values(status=final.value)
        .returning(Application.id)
    )
    transitioned = result.first() is not None
    await session.commit()
    if not transitioned:
        return ProcessOutcome.DUPLICATE
    return ProcessOutcome(final.value)


async def process_proposal_message(
    session_factory: async_sessionmaker[AsyncSession],
    body: dict[str, Any],
) -> ProcessOutcome:
    if body.get("event_type") != EVENT_SUBMITTED:
        logger.info("message_ignored", event_type=body.get("event_type"))
        return ProcessOutcome.IGNORED

    try:
        correlation_id = str(body["correlation_id"])
        tenant_id = uuid.UUID(str(body["tenant_id"]))
        application_id = uuid.UUID(str(body["payload"]["proposal_id"]))
    except (KeyError, ValueError, TypeError) as exc:
        raise MalformedMessageError("proposal message is missing required fields") from exc

    log = logger.bind(
        correlation_id=correlation_id,
        tenant_id=str(tenant_id),
        proposal_id=str(application_id),
    )

    async with session_factory() as session:
        if not await _claim(session, application_id, tenant_id):
            exists = (
                await session.execute(
                    select(Application.status).where(
                        Application.id == application_id, Application.tenant_id == tenant_id
                    )
                )
            ).scalar_one_or_none()
            if exists is None:
                log.warning("application_not_found")
                return ProcessOutcome.NOT_FOUND
            log.info("duplicate_message_discarded", current_status=exists)
            return ProcessOutcome.DUPLICATE

        outcome = await _decide(session, application_id, tenant_id)
        log.info("proposal_processed", outcome=outcome.value)
        return outcome
