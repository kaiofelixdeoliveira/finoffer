"""
Audit trail service (RFC-005).

Append-only by construction: there is deliberately no update or delete function.
Writes use the caller's session and never commit, so an audit row lives and dies with
the transaction of the fact it records. A failed write fails that transaction.
"""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from finoffer.modules.audit.models import ActorType, AuditEvent


async def record_audit_event(
    session: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    actor_type: ActorType,
    action: str,
    resource_type: str,
    resource_id: uuid.UUID,
    correlation_id: uuid.UUID | None = None,
    details: dict[str, Any] | None = None,
    occurred_at: datetime | None = None,
) -> AuditEvent:
    """Add an audit event to the caller's transaction. ``details`` must hold no personal data."""
    event = AuditEvent(
        tenant_id=tenant_id,
        occurred_at=occurred_at or datetime.now(UTC),
        actor_type=actor_type.value,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        correlation_id=correlation_id,
        details=details or {},
    )
    session.add(event)
    await session.flush()
    return event


async def list_audit_events(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    resource_type: str | None = None,
    resource_id: uuid.UUID | None = None,
) -> list[AuditEvent]:
    """Read the trail of one tenant, oldest first. Internal: there is no audit router."""
    query = select(AuditEvent).where(AuditEvent.tenant_id == tenant_id)
    if resource_type is not None:
        query = query.where(AuditEvent.resource_type == resource_type)
    if resource_id is not None:
        query = query.where(AuditEvent.resource_id == resource_id)
    result = await session.execute(query.order_by(AuditEvent.occurred_at, AuditEvent.created_at))
    return list(result.scalars().all())
