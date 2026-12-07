import json
import logging

import pytest

from app.core.observability import (
    ContextJsonFormatter, METRICS, MetricsRegistry, bind_context, current_context,
    make_traceparent, parse_traceparent, span, valid_request_id, _redact,
)


def test_w3c_traceparent_validation_and_context_binding():
    incoming = "00-0123456789abcdef0123456789abcdef-0123456789abcdef-01"
    assert parse_traceparent(incoming) == (
        "0123456789abcdef0123456789abcdef", "0123456789abcdef", "01"
    )
    assert parse_traceparent("00-00000000000000000000000000000000-0123456789abcdef-01") is None
    assert parse_traceparent("not-a-traceparent") is None
    with bind_context(request_id="req-1", traceparent=incoming, task_id="task-1", run_id="run-1"):
        ctx = current_context()
        assert ctx["trace_id"] == "0123456789abcdef0123456789abcdef"
        assert ctx["request_id"] == "req-1"
        assert ctx["task_id"] == "task-1"
        assert parse_traceparent(make_traceparent())[0] == ctx["trace_id"]
    assert current_context()["request_id"] is None


def test_invalid_request_id_is_replaced():
    assert valid_request_id("client-123") == "client-123"
    assert valid_request_id("bad id") != "bad id"


def test_metric_registry_rejects_high_cardinality_labels_and_renders_prometheus():
    registry = MetricsRegistry()
    registry.inc("agent_calls_total", labels={"operation": "llm", "outcome": "success"})
    registry.observe("agent_duration_seconds", 0.25, labels={"operation": "llm"})
    output = registry.render()
    assert "agent_calls_total{operation=\"llm\",outcome=\"success\"} 1.0" in output
    assert "agent_duration_seconds_count{operation=\"llm\"} 1" in output
    assert "agent_duration_seconds_bucket" in output
    with pytest.raises(ValueError, match="High-cardinality"):
        registry.inc("bad_metric_total", labels={"task_id": "unique-per-request"})


def test_span_records_success_and_error_metrics():
    with bind_context(request_id="req-span"):
        with span("test.operation"):
            assert current_context()["span_id"]
        with pytest.raises(RuntimeError):
            with span("test.failure"):
                raise RuntimeError("expected")
    assert "agent_spans_total{operation=\"test.operation\",outcome=\"success\"}" in METRICS.render()
    assert "agent_spans_total{operation=\"test.failure\",outcome=\"error\"}" in METRICS.render()


def test_context_json_formatter_redacts_sensitive_fields():
    record = logging.LogRecord("test", logging.INFO, __file__, 1, "event", (), None)
    record.event = "test"
    record.operation = "llm"
    record.authorization = "Bearer secret"
    payload = json.loads(ContextJsonFormatter().format(record))
    assert payload["event"] == "test"
    assert "authorization" not in payload
    assert _redact({"api_key": "secret", "nested": {"prompt": "private"}}) == {
        "api_key": "[REDACTED]", "nested": {"prompt": "[REDACTED]"}
    }


def test_api_returns_request_and_trace_headers_and_metrics_endpoint():
    from fastapi.testclient import TestClient
    from app.main import app

    traceparent = "00-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa-bbbbbbbbbbbbbbbb-01"
    with TestClient(app) as client:
        response = client.get("/", headers={"X-Request-ID": "obs-test-123", "traceparent": traceparent})
        assert response.status_code == 200
        assert response.headers["x-request-id"] == "obs-test-123"
        parsed = parse_traceparent(response.headers["traceparent"])
        assert parsed is not None and parsed[0] == "a" * 32
        assert response.json()["version"] == "0.11.0"
        metrics = client.get("/metrics")
        assert metrics.status_code == 200
        assert "http_requests_total" in metrics.text
