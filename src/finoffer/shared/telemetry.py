"""
OpenTelemetry bootstrap (RFC-003 §7.1).

Nothing is activated unless ``otel_enabled`` is true. A failure to set telemetry up is
logged and swallowed: observability must never keep the API or the worker from starting.
"""

from dataclasses import dataclass
from typing import Any

import structlog
from fastapi import FastAPI
from opentelemetry import trace
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import MetricReader, PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SimpleSpanProcessor, SpanExporter
from sqlalchemy import Engine

from finoffer.config import settings
from finoffer.shared import metrics
from finoffer.shared.metrics import AppMetrics

logger = structlog.get_logger(__name__)

# Manual spans (worker message, outbox round) use this tracer. It is a no-op until a
# provider is installed, so it costs nothing while telemetry is disabled.
tracer = trace.get_tracer(settings.app_name)

SERVER_SPAN_KEY = "finoffer.server_span"


def _stash_server_span(span: trace.Span, scope: dict[str, Any]) -> None:
    # While dependencies run, the *current* span is a child ("fastapi.dependencies"). Keep the
    # server span in the ASGI scope so request-level attributes land on the root span.
    scope[SERVER_SPAN_KEY] = span


def set_tenant_on_server_span(scope: Any, tenant_id: str) -> None:
    """Attach ``tenant_id`` to the API server span (RFC-003 §9.2). No-op without telemetry."""
    span = scope.get(SERVER_SPAN_KEY)
    if span is not None and span.is_recording():
        span.set_attribute("tenant_id", tenant_id)


@dataclass
class Telemetry:
    tracer_provider: TracerProvider
    meter_provider: MeterProvider

    def shutdown(self) -> None:
        self.meter_provider.shutdown()
        self.tracer_provider.shutdown()


def setup_telemetry(
    app: FastAPI | None = None,
    *,
    service_name: str | None = None,
    span_exporter: SpanExporter | None = None,
    metric_reader: MetricReader | None = None,
    engine: Engine | None = None,
) -> Telemetry | None:
    """Install tracing and metrics and instrument the FastAPI app and the SQLAlchemy engine.

    ``span_exporter`` and ``metric_reader`` are for tests: spans are exported synchronously
    and metrics are read in memory instead of going through OTLP. Returns the providers, or
    ``None`` when disabled or when setup failed.
    """
    if not settings.otel_enabled:
        return None

    try:
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
        from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor

        from finoffer.database import engine as default_engine

        resource = Resource.create(
            {
                "service.name": service_name or settings.otel_service_name,
                "service.version": settings.app_version,
                "deployment.environment": settings.app_env,
            }
        )

        provider = TracerProvider(resource=resource)
        if span_exporter is not None:
            provider.add_span_processor(SimpleSpanProcessor(span_exporter))
        else:
            from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter

            provider.add_span_processor(
                BatchSpanProcessor(OTLPSpanExporter(endpoint=settings.otel_exporter_otlp_endpoint))
            )

        if metric_reader is None:
            from opentelemetry.exporter.otlp.proto.grpc.metric_exporter import OTLPMetricExporter

            metric_reader = PeriodicExportingMetricReader(
                OTLPMetricExporter(endpoint=settings.otel_exporter_otlp_endpoint)
            )
        meter_provider = MeterProvider(resource=resource, metric_readers=[metric_reader])

        if isinstance(trace.get_tracer_provider(), trace.ProxyTracerProvider):
            trace.set_tracer_provider(provider)
        metrics.app_metrics = AppMetrics(meter_provider.get_meter(settings.app_name))

        # Instrument the existing objects explicitly. The global instrument() calls only
        # affect apps and engines created afterwards, and both already exist here.
        if app is not None:
            FastAPIInstrumentor.instrument_app(
                app,
                tracer_provider=provider,
                meter_provider=meter_provider,
                server_request_hook=_stash_server_span,
            )
        SQLAlchemyInstrumentor().instrument(  # type: ignore[no-untyped-call]
            engine=engine or default_engine.sync_engine,
            tracer_provider=provider,
            meter_provider=meter_provider,
        )
        return Telemetry(tracer_provider=provider, meter_provider=meter_provider)
    except Exception:
        logger.exception("telemetry_setup_failed")
        return None
