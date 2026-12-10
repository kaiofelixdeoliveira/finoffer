"""
Per-request log context isolation.

Logs carry ``tenant_id`` (bound by ``get_tenant_id``) and, when a span is active, ``trace_id``
and ``span_id``. This middleware only guarantees that nothing bound during one request is
still bound during the next one handled by the same task.

No request identifier is emitted. RFC-003 §7.1 names the HTTP-generated id ``correlation_id``,
while ADR-007 and RFC-004 already use that name for the outbox idempotency key. ADR-012
(Aceito) settles it with a distinct ``request_id``; its implementation is still pending.
"""

from starlette.types import ASGIApp, Receive, Scope, Send
from structlog.contextvars import clear_contextvars


class RequestContextMiddleware:
    """Pure ASGI middleware: clears the structlog context around one HTTP request."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        clear_contextvars()
        try:
            await self.app(scope, receive, send)
        finally:
            clear_contextvars()
