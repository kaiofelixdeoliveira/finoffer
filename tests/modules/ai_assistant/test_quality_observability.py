"""AIA-07 — per-tenant assistant metrics (no PII) and the quality gate."""

import json
import uuid
from collections import defaultdict
from typing import Any

import pytest
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader

from finoffer.modules.ai_assistant import observability
from finoffer.modules.ai_assistant.observability import (
    OTHER,
    TokenPricing,
    record_llm_call,
    record_session,
)
from finoffer.modules.ai_assistant.quality_gate import Threshold, evaluate
from finoffer.shared import metrics
from finoffer.shared.metrics import AppMetrics

TENANT_A = uuid.UUID("00000000-0000-0000-0000-00000000000a")
TENANT_B = uuid.UUID("00000000-0000-0000-0000-00000000000b")


@pytest.fixture
def reader(monkeypatch: pytest.MonkeyPatch) -> InMemoryMetricReader:
    r = InMemoryMetricReader()
    monkeypatch.setattr(
        metrics, "app_metrics", AppMetrics(MeterProvider(metric_readers=[r]).get_meter("t"))
    )
    return r


def _points(r: InMemoryMetricReader) -> dict[str, list[tuple[dict[str, Any], float]]]:
    out: dict[str, list[tuple[dict[str, Any], float]]] = defaultdict(list)
    data = r.get_metrics_data()
    for res in data.resource_metrics if data else []:
        for scope in res.scope_metrics:
            for m in scope.metrics:
                for p in m.data.data_points:
                    value = p.value if hasattr(p, "value") else p.count
                    out[m.name].append((dict(p.attributes or {}), float(value)))
    return out


def _total(points: Any, name: str, **attrs: Any) -> float:
    return float(
        sum(v for a, v in points.get(name, []) if all(a.get(k) == x for k, x in attrs.items()))
    )


def test_llm_call_is_recorded_per_tenant(reader: InMemoryMetricReader) -> None:
    pricing = TokenPricing(input_per_million=1.0, output_per_million=5.0)
    cost = record_llm_call(
        TENANT_A,
        model="m",
        outcome="ok",
        duration_seconds=0.2,
        input_tokens=1000,
        output_tokens=200,
        pricing=pricing,
    )
    record_llm_call(TENANT_B, model="m", outcome="error", duration_seconds=0.1)
    p = _points(reader)
    assert cost == pytest.approx(0.002)
    assert _total(p, "finoffer.assistant.llm.calls", tenant_id=str(TENANT_A), outcome="ok") == 1
    assert _total(p, "finoffer.assistant.llm.calls", tenant_id=str(TENANT_B), outcome="error") == 1
    assert (
        _total(p, "finoffer.assistant.llm.tokens", tenant_id=str(TENANT_A), direction="input")
        == 1000
    )
    assert _total(p, "finoffer.assistant.llm.tokens", direction="output") == 200
    assert _total(p, "finoffer.assistant.cost", tenant_id=str(TENANT_A)) == pytest.approx(0.002)
    assert _total(p, "finoffer.assistant.cost", tenant_id=str(TENANT_B)) == 0


def test_no_pricing_records_no_cost(reader: InMemoryMetricReader) -> None:
    assert (
        record_llm_call(
            TENANT_A,
            model="m",
            outcome="ok",
            duration_seconds=0.1,
            input_tokens=10,
            output_tokens=10,
        )
        == 0.0
    )
    assert "finoffer.assistant.cost" not in _points(reader)


def test_session_counter(reader: InMemoryMetricReader) -> None:
    record_session(TENANT_A, outcome="answered")
    record_session(TENANT_A, outcome="refused")
    assert _total(_points(reader), "finoffer.assistant.sessions", tenant_id=str(TENANT_A)) == 2


def test_labels_hold_no_personal_data(reader: InMemoryMetricReader) -> None:
    record_llm_call(
        TENANT_A,
        model="m",
        outcome="ok",
        duration_seconds=0.1,
        input_tokens=5,
        output_tokens=5,
        pricing=TokenPricing(1, 1),
    )
    record_session(TENANT_A, outcome="answered")
    p = _points(reader)
    keys = {k for series in p.values() for attrs, _ in series for k in attrs}
    assert keys <= {"tenant_id", "model", "outcome", "direction"}
    assert str(TENANT_B) not in json.dumps(p, default=str)


@pytest.fixture
def known_model(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(observability, "MODELS", {"m"})


def test_unknown_model_and_outcome_become_other(
    reader: InMemoryMetricReader, known_model: None
) -> None:
    record_llm_call(
        TENANT_A,
        model="user's prompt text",
        outcome="ValueError: 123-45-6789",
        duration_seconds=0.1,
    )
    record_session(TENANT_A, outcome="Maria Silva")
    p = _points(reader)
    assert _total(p, "finoffer.assistant.llm.calls", model=OTHER, outcome=OTHER) == 1
    assert _total(p, "finoffer.assistant.sessions", outcome=OTHER) == 1
    blob = json.dumps(p, default=str)
    assert "prompt text" not in blob and "123-45-6789" not in blob and "Maria" not in blob


def test_configured_model_passes_through_without_registration(
    reader: InMemoryMetricReader, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(observability, "MODELS", set())
    monkeypatch.setattr(observability.settings, "llm_model", "configured-model")
    record_llm_call(TENANT_A, model="configured-model", outcome="ok", duration_seconds=0.1)
    assert _total(_points(reader), "finoffer.assistant.llm.calls", model="configured-model") == 1


def test_known_values_pass_through(reader: InMemoryMetricReader, known_model: None) -> None:
    record_llm_call(TENANT_A, model="m", outcome="rate_limited", duration_seconds=0.1)
    record_session(TENANT_A, outcome="refused")
    p = _points(reader)
    assert _total(p, "finoffer.assistant.llm.calls", model="m", outcome="rate_limited") == 1
    assert _total(p, "finoffer.assistant.sessions", outcome="refused") == 1


def test_metrics_are_noop_without_a_real_provider() -> None:
    record_llm_call(TENANT_A, model="m", outcome="ok", duration_seconds=0.1, input_tokens=1)
    record_session(TENANT_A, outcome="answered")


def test_gate_passes_when_thresholds_are_met() -> None:
    report = {"groundedness": 0.92, "latency_p95": 1.4}
    result = evaluate(
        report, [Threshold("groundedness", 0.9), Threshold("latency_p95", 2.0, "max")]
    )
    assert result.passed


def test_gate_reports_each_violation_and_missing_metric() -> None:
    report = {"groundedness": 0.8, "latency_p95": 3.0}
    result = evaluate(
        report,
        [
            Threshold("groundedness", 0.9),
            Threshold("latency_p95", 2.0, "max"),
            Threshold("tool_calling", 1.0),
        ],
    )
    assert not result.passed
    assert {(v.metric, v.value) for v in result.violations} == {
        ("groundedness", 0.8),
        ("latency_p95", 3.0),
        ("tool_calling", None),
    }


def test_threshold_rejects_unknown_kind() -> None:
    with pytest.raises(ValueError):
        Threshold("x", 1.0, "avg")
