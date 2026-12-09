"""
Structured logging (RFC-003 §7.1).

Every log line carries the bound request context (``request_id``, ``tenant_id``, and in the
worker ``correlation_id``) and, when a span is active, ``trace_id`` and ``span_id``.
"""

from typing import Any

import structlog
from opentelemetry import trace
from structlog.contextvars import merge_contextvars
from structlog.typing import EventDict, Processor, WrappedLogger


def add_trace_context(_: WrappedLogger, __: str, event_dict: EventDict) -> EventDict:
    context = trace.get_current_span().get_span_context()
    if context.is_valid:
        event_dict["trace_id"] = format(context.trace_id, "032x")
        event_dict["span_id"] = format(context.span_id, "016x")
    return event_dict


SHARED_PROCESSORS: list[Processor] = [
    merge_contextvars,
    add_trace_context,
    structlog.processors.add_log_level,
    structlog.processors.TimeStamper(fmt="iso", utc=True),
]


def configure_logging(renderer: Any = None) -> None:
    structlog.configure(
        processors=[*SHARED_PROCESSORS, renderer or structlog.processors.JSONRenderer()],
    )
