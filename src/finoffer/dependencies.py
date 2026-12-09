import uuid
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession
from structlog.contextvars import bind_contextvars

from finoffer.database import get_db_session
from finoffer.shared.telemetry import set_tenant_on_server_span

DbSession = Annotated[AsyncSession, Depends(get_db_session)]


async def get_tenant_id(
    request: Request, x_tenant_id: Annotated[str | None, Header()] = None
) -> uuid.UUID:
    """
    Extracts tenant_id from the authenticated context.

    In production this will be derived from the JWT token.
    For the MVP, accepts X-Tenant-Id header (development only).
    """
    if x_tenant_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Tenant context required",
        )
    try:
        tenant_id = uuid.UUID(x_tenant_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid tenant ID format",
        ) from exc
    bind_contextvars(tenant_id=str(tenant_id))
    set_tenant_on_server_span(request.scope, str(tenant_id))
    return tenant_id


TenantId = Annotated[uuid.UUID, Depends(get_tenant_id)]
