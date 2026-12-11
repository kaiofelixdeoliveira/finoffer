import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from finoffer.modules.application_workflow.models import Application, ApplicationStatus
from finoffer.modules.application_workflow.schemas import ApplicationCreate
from finoffer.modules.audit.models import ActorType
from finoffer.modules.audit.service import record_audit_event
from finoffer.modules.customer.service import get_customer
from finoffer.modules.product_catalog.service import get_product
from finoffer.shared import metrics
from finoffer.shared.metrics import tenant_attributes
from finoffer.shared.outbox import OutboxEvent
from finoffer.shared.request_context import current_request_id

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
            # ADR-012: lets the worker correlate its logs and spans with the originating request.
            **({"request_id": request_id} if (request_id := current_request_id()) else {}),
        },
    )
    # The application, its outbox row and its audit row share the request transaction:
    # they commit or roll back together (ADR-007, RFC-005).
    db.add(application)
    db.add(event)
    await record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_type=ActorType.API,
        action="application.created",
        resource_type=AGGREGATE,
        resource_id=application.id,
        correlation_id=event_id,
        details={
            "to": ApplicationStatus.PENDING.value,
            "customer_id": str(payload.customer_id),
            "product_id": str(payload.product_id),
        },
    )
    await db.refresh(application)
    metrics.app_metrics.proposals_requested.add(1, tenant_attributes(tenant_id))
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
