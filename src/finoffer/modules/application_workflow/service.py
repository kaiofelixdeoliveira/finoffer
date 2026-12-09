import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from finoffer.modules.application_workflow.models import Application, ApplicationStatus
from finoffer.modules.application_workflow.schemas import ApplicationCreate
from finoffer.modules.customer.service import get_customer
from finoffer.modules.product_catalog.service import get_product
from finoffer.shared.outbox import OutboxEvent

AGGREGATE = "application"
EVENT_SUBMITTED = "proposal_submitted"


async def create_application(
    db: AsyncSession,
    payload: ApplicationCreate,
    tenant_id: uuid.UUID,
) -> Application | None:
    if await get_customer(db, payload.customer_id, tenant_id) is None:
        return None
    if await get_product(db, payload.product_id, tenant_id) is None:
        return None

    application = Application(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        customer_id=payload.customer_id,
        product_id=payload.product_id,
        recommendation_id=payload.recommendation_id,
        status=ApplicationStatus.PENDING.value,
    )
    # The outbox row id doubles as correlation_id: stable across publisher retries,
    # so the worker can deduplicate redelivered messages (ADR-007, RFC-004).
    event_id = uuid.uuid4()
    event = OutboxEvent(
        id=event_id,
        tenant_id=tenant_id,
        aggregate=AGGREGATE,
        event_type=EVENT_SUBMITTED,
        payload={
            "correlation_id": str(event_id),
            "proposal_id": str(application.id),
            "customer_id": str(payload.customer_id),
            "product_id": str(payload.product_id),
            "recommendation_id": (
                str(payload.recommendation_id) if payload.recommendation_id else None
            ),
            "initial_status": ApplicationStatus.PENDING.value,
        },
    )
    # Both rows share the request transaction: they commit or roll back together (ADR-007).
    db.add(application)
    db.add(event)
    await db.flush()
    await db.refresh(application)
    return application


async def get_application(
    db: AsyncSession,
    application_id: uuid.UUID,
    tenant_id: uuid.UUID,
) -> Application | None:
    result = await db.execute(
        select(Application).where(
            Application.id == application_id,
            Application.tenant_id == tenant_id,
        )
    )
    return result.scalar_one_or_none()
