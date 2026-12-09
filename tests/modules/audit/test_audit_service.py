"""Unit tests for AUD-01 — audit model and service."""

import inspect
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from finoffer.modules.audit import service
from finoffer.modules.audit.models import ActorType, AuditEvent
from finoffer.modules.audit.service import list_audit_events, record_audit_event
from tests.conftest import OTHER_TENANT_ID, TEST_TENANT_ID

RESOURCE_ID = uuid.uuid4()


async def _count(db: AsyncSession) -> int:
    return int((await db.execute(select(func.count()).select_from(AuditEvent))).scalar_one())


@pytest.mark.asyncio
async def test_record_writes_every_field(db_session: AsyncSession) -> None:
    correlation_id = uuid.uuid4()

    event = await record_audit_event(
        db_session,
        tenant_id=TEST_TENANT_ID,
        actor_type=ActorType.WORKER,
        action="application.approved",
        resource_type="application",
        resource_id=RESOURCE_ID,
        correlation_id=correlation_id,
        details={"from": "PROCESSING", "to": "APPROVED"},
    )

    assert event.tenant_id == TEST_TENANT_ID
    assert event.actor_type == "worker"
    assert event.actor_id is None
    assert event.action == "application.approved"
    assert event.resource_type == "application"
    assert event.resource_id == RESOURCE_ID
    assert event.correlation_id == correlation_id
    assert event.details == {"from": "PROCESSING", "to": "APPROVED"}
    assert event.occurred_at is not None


@pytest.mark.asyncio
async def test_optional_fields_default_to_empty(db_session: AsyncSession) -> None:
    event = await record_audit_event(
        db_session,
        tenant_id=TEST_TENANT_ID,
        actor_type=ActorType.API,
        action="application.created",
        resource_type="application",
        resource_id=RESOURCE_ID,
    )

    assert event.correlation_id is None
    assert event.details == {}


@pytest.mark.asyncio
async def test_rollback_of_the_callers_transaction_leaves_no_event(
    db_session: AsyncSession,
) -> None:
    await record_audit_event(
        db_session,
        tenant_id=TEST_TENANT_ID,
        actor_type=ActorType.API,
        action="application.created",
        resource_type="application",
        resource_id=RESOURCE_ID,
    )
    assert await _count(db_session) == 1

    await db_session.rollback()

    assert await _count(db_session) == 0


@pytest.mark.asyncio
async def test_service_never_commits(db_session: AsyncSession) -> None:
    source = inspect.getsource(service)
    assert "commit(" not in source


def test_service_is_append_only() -> None:
    public = [
        name
        for name, obj in inspect.getmembers(service, inspect.iscoroutinefunction)
        if not name.startswith("_")
    ]
    assert sorted(public) == ["list_audit_events", "record_audit_event"]
    forbidden = ("update", "delete", "remove", "edit", "purge")
    assert not [name for name in dir(service) if name.startswith(forbidden)]


@pytest.mark.asyncio
async def test_each_tenant_reads_only_its_own_events(db_session: AsyncSession) -> None:
    for tenant in (TEST_TENANT_ID, OTHER_TENANT_ID):
        await record_audit_event(
            db_session,
            tenant_id=tenant,
            actor_type=ActorType.SYSTEM,
            action="application.created",
            resource_type="application",
            resource_id=RESOURCE_ID,
        )

    mine = await list_audit_events(db_session, TEST_TENANT_ID)
    theirs = await list_audit_events(db_session, OTHER_TENANT_ID)

    assert [e.tenant_id for e in mine] == [TEST_TENANT_ID]
    assert [e.tenant_id for e in theirs] == [OTHER_TENANT_ID]


@pytest.mark.asyncio
async def test_list_filters_by_resource_and_orders_oldest_first(
    db_session: AsyncSession,
) -> None:
    base = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)
    other_resource = uuid.uuid4()
    for minutes, action, resource in [
        (2, "application.approved", RESOURCE_ID),
        (0, "application.created", RESOURCE_ID),
        (1, "application.processing", RESOURCE_ID),
        (0, "application.created", other_resource),
    ]:
        await record_audit_event(
            db_session,
            tenant_id=TEST_TENANT_ID,
            actor_type=ActorType.API,
            action=action,
            resource_type="application",
            resource_id=resource,
            occurred_at=base + timedelta(minutes=minutes),
        )

    trail = await list_audit_events(
        db_session, TEST_TENANT_ID, resource_type="application", resource_id=RESOURCE_ID
    )

    assert [e.action for e in trail] == [
        "application.created",
        "application.processing",
        "application.approved",
    ]


def test_no_audit_router_is_mounted() -> None:
    from finoffer.main import app

    paths = [getattr(route, "path", "") for route in app.routes]
    assert not [p for p in paths if "audit" in p]
