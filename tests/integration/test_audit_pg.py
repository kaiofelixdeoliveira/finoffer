"""Integration test: the audit trail keeps tenants apart on a real PostgreSQL."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from finoffer.modules.audit.models import ActorType
from finoffer.modules.audit.service import list_audit_events, record_audit_event
from tests.integration.conftest import TENANT_A_ID, TENANT_B_ID


@pytest.mark.asyncio
async def test_each_tenant_reads_only_its_own_trail_and_json_details_round_trip(
    pg_session: AsyncSession,
) -> None:
    resource = uuid.uuid4()
    base = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)
    for tenant in (TENANT_A_ID, TENANT_B_ID):
        for minutes, action in [(1, "application.processing"), (0, "application.created")]:
            await record_audit_event(
                pg_session,
                tenant_id=tenant,
                actor_type=ActorType.WORKER,
                action=action,
                resource_type="application",
                resource_id=resource,
                correlation_id=uuid.uuid4(),
                details={"from": "PENDING", "to": "PROCESSING", "tenant": str(tenant)},
                occurred_at=base + timedelta(minutes=minutes),
            )
    await pg_session.commit()

    for tenant in (TENANT_A_ID, TENANT_B_ID):
        trail = await list_audit_events(pg_session, tenant, "application", resource)

        assert [e.action for e in trail] == ["application.created", "application.processing"]
        assert {e.tenant_id for e in trail} == {tenant}
        assert all(e.details["tenant"] == str(tenant) for e in trail)
        assert all(isinstance(e.correlation_id, uuid.UUID) for e in trail)
