"""
Application metrics (RFC-003 §7.2).

Instruments are created from a meter. Until ``setup_telemetry`` installs a real
``MeterProvider`` (only when ``otel_enabled`` is true) the default meter is a no-op, so
recording a metric costs nothing and needs no collector.

HTTP rate, errors and latency come from the FastAPI instrumentation, and the DB pool
connection count from the SQLAlchemy instrumentation; neither is redefined here.

Labels carry only low-cardinality identifiers: ``outcome``, ``tenant_id``, ``direction`` and ``model``. Never personal
data.
"""

import uuid
from collections.abc import Iterable
from dataclasses import dataclass

from opentelemetry import metrics as otel_metrics
from opentelemetry.metrics import CallbackOptions, Meter, Observation


@dataclass
class _OutboxLag:
    pending: int = 0
    oldest_pending_age_seconds: float = 0.0


def tenant_attributes(tenant_id: uuid.UUID | str) -> dict[str, str]:
    return {"tenant_id": str(tenant_id)}


class AppMetrics:
    def __init__(self, meter: Meter) -> None:
        self._lag = _OutboxLag()

        # Business
        self.proposals_requested = meter.create_counter(
            "finoffer.proposals.requested",
            unit="{proposal}",
            description="Proposals requested through POST /v1/applications",
        )
        self.proposals_processed = meter.create_counter(
            "finoffer.proposals.processed",
            unit="{proposal}",
            description="Proposals the worker moved to a final state, by outcome",
        )
        self.proposal_processing_seconds = meter.create_histogram(
            "finoffer.proposals.processing.duration",
            unit="s",
            description="Time the worker took to process a proposal message",
        )
        self.recommendation_requests = meter.create_counter(
            "finoffer.recommendations.requests",
            unit="{request}",
            description="Recommendation requests served",
        )
        self.offers_served = meter.create_counter(
            "finoffer.offers.served",
            unit="{offer}",
            description="Offers returned, summed across recommendation responses",
        )

        # AI assistant (R7 / AIA-07): per-tenant usage, latency and cost, never content
        self.assistant_llm_calls = meter.create_counter(
            "finoffer.assistant.llm.calls",
            unit="{call}",
            description="LLM provider calls made by the assistant, by outcome",
        )
        self.assistant_llm_tokens = meter.create_counter(
            "finoffer.assistant.llm.tokens",
            unit="{token}",
            description="Tokens used by assistant LLM calls, by direction (input/output)",
        )
        self.assistant_llm_duration = meter.create_histogram(
            "finoffer.assistant.llm.duration",
            unit="s",
            description="Latency of assistant LLM provider calls",
        )
        self.assistant_cost = meter.create_counter(
            "finoffer.assistant.cost",
            unit="USD",
            description="Estimated LLM cost of assistant sessions",
        )
        self.assistant_sessions = meter.create_counter(
            "finoffer.assistant.sessions",
            unit="{session}",
            description="Assistant chat sessions completed, by outcome",
        )

        # Operational: worker
        self.messages_processed = meter.create_counter(
            "finoffer.worker.messages.processed",
            unit="{message}",
            description="SQS messages the worker handled without error, by outcome",
        )
        self.messages_failed = meter.create_counter(
            "finoffer.worker.messages.failed",
            unit="{message}",
            description="SQS messages the worker failed to process",
        )

        # Operational: outbox
        self.outbox_events_published = meter.create_counter(
            "finoffer.outbox.events.published",
            unit="{event}",
            description="Outbox events published to SQS",
        )
        meter.create_observable_gauge(
            "finoffer.outbox.events.pending",
            callbacks=[self._observe_pending],
            unit="{event}",
            description="Outbox events waiting to be published",
        )
        meter.create_observable_gauge(
            "finoffer.outbox.oldest_pending.age",
            callbacks=[self._observe_oldest_pending_age],
            unit="s",
            description="Age of the oldest outbox event still waiting to be published",
        )

    def set_outbox_lag(self, pending: int, oldest_pending_age_seconds: float) -> None:
        """Updated by the publisher each round; the gauges report the latest values."""
        self._lag = _OutboxLag(pending, oldest_pending_age_seconds)

    def _observe_pending(self, options: CallbackOptions) -> Iterable[Observation]:
        yield Observation(self._lag.pending)

    def _observe_oldest_pending_age(self, options: CallbackOptions) -> Iterable[Observation]:
        yield Observation(self._lag.oldest_pending_age_seconds)


# Replaced by setup_telemetry() when telemetry is enabled. Call sites must read it through
# this module (``metrics.app_metrics``) so the replacement is seen.
app_metrics = AppMetrics(otel_metrics.get_meter("finoffer"))
