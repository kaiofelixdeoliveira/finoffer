import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import JSON, DateTime, Index, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from finoffer.shared.base import TenantBase


class ActorType(StrEnum):
    API = "api"
    WORKER = "worker"
    SYSTEM = "system"


class AuditEvent(TenantBase):
    """Append-only audit trail row (RFC-005). Written in the audited fact's transaction."""

    __tablename__ = "audit_events"
    __table_args__ = (
        Index(
            "ix_audit_events_tenant_resource",
            "tenant_id",
            "resource_type",
            "resource_id",
            "occurred_at",
        ),
    )

    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    actor_type: Mapped[str] = mapped_column(String(16), nullable=False)
    # Reserved for the JWT subject once ADR-010 moves past the MVP header; null today.
    actor_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(50), nullable=False)
    resource_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True, native_uuid=False), nullable=False
    )
    correlation_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True, native_uuid=False), nullable=True
    )
    details: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
