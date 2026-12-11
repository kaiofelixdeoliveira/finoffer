"""
Request correlation (ADR-012, RFC-003 §7.1).

Each HTTP request has a ``request_id``, bound to the logs and to the server span, echoed in
the ``X-Request-Id`` response header, and carried to the worker in the outbox payload. It is
NOT the outbox ``correlation_id``, which is the worker's idempotency key (ADR-007, RFC-004).

A client-supplied ``X-Request-Id`` is adopted only when it is a canonical UUID. Anything
else (free text, a CPF, a name, a UUID in another notation) is replaced by a server-generated
UUID, so a caller cannot push personal data into logs, spans or events through this header.
"""

import uuid
from typing import Any

import structlog
from opentelemetry import trace
from starlette.datastructures import MutableHeaders
from starlette.requests import Request
from starlette.responses import PlainTextResponse, Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send
from structlog.contextvars import bind_contextvars, clear_contextvars, get_contextvars

logger = structlog.get_logger(__name__)

REQUEST_ID_HEADER = "X-Request-Id"
_SCOPE_KEY = "finoffer.request_id"


def valid_request_id(raw: object) -> str | None:
    """Return ``raw`` normalised to a lowercase canonical UUID, or ``None`` if it is not one."""
    if not isinstance(raw, str):
        return None
    try:
        parsed = uuid.UUID(raw)
    except ValueError:
        return None
    canonical = str(parsed)
    return canonical if canonical == raw.lower() else None


def sanitize_request_id(raw: object) -> str:
    """Adopt ``raw`` if it is a canonical UUID, otherwise generate a fresh one."""
    return valid_request_id(raw) or str(uuid.uuid4())


def current_request_id() -> str | None:
    value = get_contextvars().get("request_id")
    return value if isinstance(value, str) else None


class RequestContextMiddleware:
    """Pure ASGI middleware: owns the ``request_id`` and the log context of one HTTP request."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        header_name = REQUEST_ID_HEADER.lower().encode()
        supplied = next(
            (value.decode("latin-1") for name, value in scope["headers"] if name == header_name),
            None,
        )
        request_id = sanitize_request_id(supplied)
        # Kept in the scope too: the 500 response is built outside this middleware, after
        # the contextvar below has been cleared.
        scope[_SCOPE_KEY] = request_id

        span = trace.get_current_span()
        if span.is_recording():
            span.set_attribute("request_id", request_id)

        async def send_with_request_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers: Any = MutableHeaders(scope=message)
                headers[REQUEST_ID_HEADER] = request_id
            await send(message)

        clear_contextvars()
        bind_contextvars(request_id=request_id)
        try:
            await self.app(scope, receive, send_with_request_id)
        finally:
            clear_contextvars()


async def unhandled_exception_handler(request: Request, exc: Exception) -> Response:
    """Same 500 as Starlette's default, plus ``X-Request-Id``.

    Starlette builds an unhandled-exception response in ``ServerErrorMiddleware``, which sits
    outside every application middleware, so ``RequestContextMiddleware`` never sees it.
    Starlette still re-raises the exception afterwards, so the server's own traceback log is
    unchanged; this handler adds a structured log that carries the ``request_id``.
    """
    request_id = request.scope.get(_SCOPE_KEY)
    # The bound context is already cleared here, so the id is added explicitly. Without this
    # log the id returned to the client could not be used to find the failure server-side.
    logger.error(
        "unhandled_exception",
        request_id=request_id,
        method=request.method,
        path=request.url.path,
        exc_info=exc,
    )
    headers = {REQUEST_ID_HEADER: request_id} if request_id else None
    return PlainTextResponse("Internal Server Error", status_code=500, headers=headers)
