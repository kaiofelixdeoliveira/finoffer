"""
Request correlation (RFC-003 §7.1, PRD R8).

``request_id`` identifies one HTTP request across logs, spans and, through the outbox
payload, the worker that later processes it. It is NOT the outbox ``correlation_id``,
which is the worker's idempotency key (ADR-007, RFC-004).

A caller-supplied ``X-Request-Id`` is accepted only when it is a canonical UUID. Anything
else is replaced by a server-generated UUID, so a caller cannot push free text (a CPF or a
name) into logs, spans or events through this header.
"""

import uuid
from typing import Any

from opentelemetry import trace
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send
from structlog.contextvars import bind_contextvars, get_contextvars, unbind_contextvars

REQUEST_ID_HEADER = "X-Request-Id"


def sanitize_request_id(raw: str | None) -> str:
    """Return ``raw`` if it is a canonical UUID, otherwise a fresh UUID."""
    if raw is not None:
        try:
            parsed = uuid.UUID(raw)
        except ValueError:
            parsed = None
        if parsed is not None and str(parsed) == raw.lower():
            return str(parsed)
    return str(uuid.uuid4())


def current_request_id() -> str | None:
    value = get_contextvars().get("request_id")
    return value if isinstance(value, str) else None


class RequestIdMiddleware:
    """Pure ASGI middleware: binds ``request_id`` for the duration of one HTTP request."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        raw = next(
            (
                v.decode("latin-1")
                for k, v in scope["headers"]
                if k == REQUEST_ID_HEADER.lower().encode()
            ),
            None,
        )
        request_id = sanitize_request_id(raw)

        span = trace.get_current_span()
        if span.is_recording():
            span.set_attribute("request_id", request_id)

        async def send_with_request_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers: Any = MutableHeaders(scope=message)
                headers[REQUEST_ID_HEADER] = request_id
            await send(message)

        bind_contextvars(request_id=request_id)
        try:
            await self.app(scope, receive, send_with_request_id)
        finally:
            # tenant_id is bound later by get_tenant_id(); clear both so nothing leaks
            # into the next request handled by the same task.
            unbind_contextvars("request_id", "tenant_id")
