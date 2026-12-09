"""
Request correlation (RFC-003 §7.1).

Each HTTP request gets a server-generated ``request_id``, bound to the logs and to the
server span for the duration of the request. It is NOT the outbox ``correlation_id``,
which is the worker's idempotency key (ADR-007, RFC-004).

Deliberately out of scope until ADR-012 is accepted: honoring a client ``X-Request-Id``,
echoing it in the response, and propagating it to the worker through the outbox payload.
Nothing a client sends ever reaches logs or spans through this module.
"""

import uuid

from opentelemetry import trace
from starlette.types import ASGIApp, Receive, Scope, Send
from structlog.contextvars import bind_contextvars, unbind_contextvars


class RequestIdMiddleware:
    """Pure ASGI middleware: binds a generated ``request_id`` for one HTTP request."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = str(uuid.uuid4())
        span = trace.get_current_span()
        if span.is_recording():
            span.set_attribute("request_id", request_id)

        bind_contextvars(request_id=request_id)
        try:
            await self.app(scope, receive, send)
        finally:
            # tenant_id is bound later by get_tenant_id(); clear both so nothing leaks
            # into the next request handled by the same task.
            unbind_contextvars("request_id", "tenant_id")
