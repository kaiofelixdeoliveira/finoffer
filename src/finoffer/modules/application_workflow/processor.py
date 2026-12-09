"""
Proposal processing (FR-10, RFC-004).

Decision rule: the worker re-evaluates eligibility with the deterministic engine.
Eligible -> APPROVED, not eligible -> REJECTED. No LLM is involved.

Idempotency without a side table: the application status is the state machine.
  1. Claim (txn 1):  PENDING -> PROCESSING, conditional UPDATE, audited.
  2. Decide (txn 2): PROCESSING -> APPROVED | REJECTED, conditional UPDATE, audited.
A redelivery after a crash between the two finds PROCESSING and resumes without a new
audit event (it is not a transition). A redelivery after the final transition matches no
row and is discarded without error. Each audit row shares the transaction of its transition.
"""

import uuid
from enum import StrEnum
from typing import Any

import structlog
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from finoffer.modules.application_workflow.models import Application, ApplicationStatus
from finoffer.modules.application_workflow.service import AGGREGATE, EVENT_SUBMITTED
from finoffer.modules.audit.models import ActorType
from finoffer.modules.audit.service import record_audit_event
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


class _Claim(StrEnum):
    NEW = "NEW"  # PENDING -> PROCESSING: a real transition, audited
    RESUMED = "RESUMED"  # already PROCESSING (redelivery after a crash): not a transition
    UNAVAILABLE = "UNAVAILABLE"  # final or missing


class MalformedMessageError(ValueError):
    """The message cannot be parsed. It is left on the queue so SQS redrives it to the DLQ."""


async def _audit_transition(
    session: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    application_id: uuid.UUID,
    correlation_id: uuid.UUID,
    action: str,
    previous: str,
    new: str,
) -> None:
    await record_audit_event(
        session,
        tenant_id=tenant_id,
        actor_type=ActorType.WORKER,
        action=action,
        resource_type=AGGREGATE,
        resource_id=application_id,
        correlation_id=correlation_id,
        details={"from": previous, "to": new},
    )


async def _claim(
    session: AsyncSession,
    application_id: uuid.UUID,
    tenant_id: uuid.UUID,
    correlation_id: uuid.UUID,
) -> _Claim:
    result = await session.execute(
        update(Application)
        .where(
            Application.id == application_id,
            Application.tenant_id == tenant_id,
            Application.status == ApplicationStatus.PENDING.value,
        )
        .values(status=ApplicationStatus.PROCESSING.value)
        .returning(Application.id)
    )
    if result.first() is not None:
        # Same transaction as the transition: if the audit write fails, the claim is undone.
        await _audit_transition(
            session,
            tenant_id=tenant_id,
            application_id=application_id,
            correlation_id=correlation_id,
            action="application.processing",
            previous=ApplicationStatus.PENDING.value,
            new=ApplicationStatus.PROCESSING.value,
        )
        await session.commit()
        return _Claim.NEW

    still_processing = (
        await session.execute(
            select(Application.id).where(
                Application.id == application_id,
                Application.tenant_id == tenant_id,
                Application.status == ApplicationStatus.PROCESSING.value,
            )
        )
    ).first() is not None
    await session.commit()
    return _Claim.RESUMED if still_processing else _Claim.UNAVAILABLE


async def _decide(
    session: AsyncSession,
    application_id: uuid.UUID,
    tenant_id: uuid.UUID,
    correlation_id: uuid.UUID,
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
    if not transitioned:
        await session.commit()
        return ProcessOutcome.DUPLICATE
    await _audit_transition(
        session,
        tenant_id=tenant_id,
        application_id=application_id,
        correlation_id=correlation_id,
        action=f"application.{final.value.lower()}",
        previous=ApplicationStatus.PROCESSING.value,
        new=final.value,
    )
    await session.commit()
    return ProcessOutcome(final.value)


async def process_proposal_message(
    session_factory: async_sessionmaker[AsyncSession],
    body: dict[str, Any],
) -> ProcessOutcome:
    if body.get("event_type") != EVENT_SUBMITTED:
        logger.info("message_ignored", event_type=body.get("event_type"))
        return ProcessOutcome.IGNORED

    try:
        correlation_id = uuid.UUID(str(body["correlation_id"]))
        tenant_id = uuid.UUID(str(body["tenant_id"]))
        application_id = uuid.UUID(str(body["payload"]["proposal_id"]))
    except (KeyError, ValueError, TypeError) as exc:
        raise MalformedMessageError("proposal message is missing required fields") from exc

    log = logger.bind(
        correlation_id=str(correlation_id),
        tenant_id=str(tenant_id),
        proposal_id=str(application_id),
    )

    async with session_factory() as session:
        if await _claim(session, application_id, tenant_id, correlation_id) is _Claim.UNAVAILABLE:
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

        outcome = await _decide(session, application_id, tenant_id, correlation_id)
        log.info("proposal_processed", outcome=outcome.value)
        return outcome
