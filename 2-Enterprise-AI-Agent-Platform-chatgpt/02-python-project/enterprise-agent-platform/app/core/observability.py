"""Low-dependency observability primitives for API and worker processes.

Trace context follows W3C traceparent. Metrics use a small Prometheus text exporter so
local tests do not require an external monitoring backend. OpenTelemetry export is optional.
"""
from __future__ import annotations

import contextvars
import json
import logging
import re
import time
import uuid
from collections import defaultdict
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
from threading import RLock
from typing import Any

_TRACE_ID = contextvars.ContextVar("trace_id", default=None)
_SPAN_ID = contextvars.ContextVar("span_id", default=None)
_REQUEST_ID = contextvars.ContextVar("request_id", default=None)
_TASK_ID = contextvars.ContextVar("task_id", default=None)
_RUN_ID = contextvars.ContextVar("run_id", default=None)
_TRACE_FLAGS = contextvars.ContextVar("trace_flags", default="01")
_TRACEPARENT_RE = re.compile(r"^00-([0-9a-f]{32})-([0-9a-f]{16})-([0-9a-f]{2})$")
_SAFE_ID = re.compile(r"^[A-Za-z0-9_.:-]{1,128}$")


def _new_hex(size: int) -> str:
    return uuid.uuid4().hex[:size]


def valid_request_id(value: str | None) -> str:
    return value if value and _SAFE_ID.fullmatch(value) else str(uuid.uuid4())


def parse_traceparent(value: str | None) -> tuple[str, str, str] | None:
    if not value:
        return None
    match = _TRACEPARENT_RE.fullmatch(value.strip().lower())
    if not match:
        return None
    trace_id, parent_id, flags = match.groups()
    if set(trace_id) == {"0"} or set(parent_id) == {"0"}:
        return None
    return trace_id, parent_id, flags


def current_context() -> dict[str, str | None]:
    return {"trace_id": _TRACE_ID.get(), "span_id": _SPAN_ID.get(),
            "request_id": _REQUEST_ID.get(), "task_id": _TASK_ID.get(),
            "run_id": _RUN_ID.get()}


@contextmanager
def bind_context(*, request_id: str | None = None, traceparent: str | None = None,
                 task_id: str | None = None, run_id: str | None = None):
    parsed = parse_traceparent(traceparent)
    tokens = []
    values = [(_REQUEST_ID, request_id or _REQUEST_ID.get()),
              (_TRACE_ID, parsed[0] if parsed else (_TRACE_ID.get() or _new_hex(32))),
              (_SPAN_ID, parsed[1] if parsed else _new_hex(16)),
              (_TRACE_FLAGS, parsed[2] if parsed else "01"),
              (_TASK_ID, task_id if task_id is not None else _TASK_ID.get()),
              (_RUN_ID, run_id if run_id is not None else _RUN_ID.get())]
    otel_token = None
    try:
        for var, value in values:
            tokens.append((var, var.set(value)))
        if parsed:
            try:
                from opentelemetry import context as otel_context
                from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator
                otel_token = otel_context.attach(
                    TraceContextTextMapPropagator().extract({"traceparent": traceparent})
                )
            except ImportError:
                pass
        yield current_context()
    finally:
        if otel_token is not None:
            from opentelemetry import context as otel_context
            otel_context.detach(otel_token)
        for var, token in reversed(tokens):
            var.reset(token)


def make_traceparent() -> str:
    return f"00-{_TRACE_ID.get() or _new_hex(32)}-{_SPAN_ID.get() or _new_hex(16)}-{_TRACE_FLAGS.get()}"


_SENSITIVE_KEYS = re.compile(r"(authorization|api[_-]?key|password|secret|token|cookie|email|prompt|content|description)", re.I)


def _redact(value: Any, key: str = "") -> Any:
    if _SENSITIVE_KEYS.search(key):
        return "[REDACTED]"
    if isinstance(value, dict):
        return {str(k): _redact(v, str(k)) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_redact(v) for v in value[:50]]
    if isinstance(value, str):
        return value[:500]
    return value


class ContextJsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {"timestamp": self.formatTime(record, self.datefmt),
                   "level": record.levelname, "logger": record.name,
                   "message": record.getMessage(), **current_context()}
        for key in ("event", "method", "path", "status_code", "duration_ms", "operation",
                    "error_type", "service_name"):
            if hasattr(record, key):
                payload[key] = getattr(record, key)
        return json.dumps(_redact(payload), ensure_ascii=False, default=str)


@dataclass
class _Metric:
    kind: str
    help: str
    values: dict[tuple[tuple[str, str], ...], float]
    observations: dict[tuple[tuple[str, str], ...], dict[str, Any]]


class MetricsRegistry:
    """Thread-safe, low-cardinality Prometheus exposition registry."""
    def __init__(self):
        self._metrics: dict[str, _Metric] = {}
        self._lock = RLock()

    @staticmethod
    def _labels(labels: dict[str, Any] | None) -> tuple[tuple[str, str], ...]:
        clean = {}
        for key, value in (labels or {}).items():
            if key not in {"method", "route", "status", "operation", "provider", "outcome", "agent"}:
                raise ValueError(f"High-cardinality or unsupported metric label: {key}")
            clean[key] = str(value)[:64]
        return tuple(sorted(clean.items()))

    def _metric(self, name: str, kind: str, help_text: str) -> _Metric:
        if not re.fullmatch(r"[a-zA-Z_:][a-zA-Z0-9_:]*", name):
            raise ValueError("Invalid Prometheus metric name")
        metric = self._metrics.get(name)
        if metric and metric.kind != kind:
            raise ValueError(f"Metric {name} already registered as {metric.kind}")
        if not metric:
            metric = self._metrics[name] = _Metric(
                kind, help_text, defaultdict(float),
                defaultdict(lambda: {"count": 0, "sum": 0.0, "buckets": defaultdict(int)}),
            )
        return metric

    def inc(self, name: str, value: float = 1, *, labels: dict[str, Any] | None = None,
            help_text: str = ""):
        with self._lock:
            metric = self._metric(name, "counter", help_text)
            clean_labels = self._labels(labels)
            metric.values[clean_labels] += value
            instrument = _otel_instrument(name, "counter", help_text)
            if instrument:
                instrument.add(value, attributes=dict(clean_labels))

    def observe(self, name: str, value: float, *, labels: dict[str, Any] | None = None,
                help_text: str = ""):
        with self._lock:
            metric = self._metric(name, "histogram", help_text)
            clean_labels = self._labels(labels)
            aggregate = metric.observations[clean_labels]
            aggregate["count"] += 1
            aggregate["sum"] += float(value)
            for boundary in (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0):
                if value <= boundary:
                    aggregate["buckets"][boundary] += 1
            aggregate["buckets"]["+Inf"] += 1
            instrument = _otel_instrument(name, "histogram", help_text)
            if instrument:
                instrument.record(float(value), attributes=dict(clean_labels))

    def render(self) -> str:
        lines = []
        with self._lock:
            for name, metric in sorted(self._metrics.items()):
                lines += [f"# HELP {name} {metric.help or name}", f"# TYPE {name} {metric.kind}"]
                if metric.kind == "counter":
                    for labels, value in sorted(metric.values.items()):
                        lines.append(_sample(name, labels, value))
                else:
                    buckets = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, "+Inf")
                    for labels, aggregate in sorted(metric.observations.items()):
                        for boundary in buckets:
                            bucket_labels = tuple(sorted((*labels, ("le", str(boundary)))))
                            lines.append(_sample(name + "_bucket", bucket_labels,
                                                  aggregate["buckets"].get(boundary, 0)))
                        lines.append(_sample(name + "_count", labels, aggregate["count"]))
                        lines.append(_sample(name + "_sum", labels, aggregate["sum"]))
        return "\n".join(lines) + ("\n" if lines else "")


def _sample(name: str, labels: tuple[tuple[str, str], ...], value: float) -> str:
    suffix = "{" + ",".join(f'{k}="{v.replace(chr(34), chr(92)+chr(34))}"' for k, v in labels) + "}" if labels else ""
    return f"{name}{suffix} {value}"


METRICS = MetricsRegistry()
_OTEL_TRACER = None
_OTEL_METER = None
_OTEL_CONFIGURED = False
_OTEL_ATTEMPTED = False
_OTEL_INSTRUMENTS: dict[tuple[str, str], Any] = {}
_OTEL_TRACE_PROVIDER = None
_OTEL_METER_PROVIDER = None
_OTEL_ATEXIT_REGISTERED = False


def configure_otel(*, enabled: bool, service_name: str, endpoint: str | None = None, sample_ratio: float = 1.0) -> bool:
    """Configure OTLP traces and metrics once per process; exporter failure is non-fatal."""
    global _OTEL_TRACER, _OTEL_METER, _OTEL_CONFIGURED, _OTEL_ATTEMPTED
    global _OTEL_TRACE_PROVIDER, _OTEL_METER_PROVIDER, _OTEL_ATEXIT_REGISTERED
    if not enabled:
        return False
    if _OTEL_CONFIGURED:
        return True
    if _OTEL_ATTEMPTED:
        return False
    _OTEL_ATTEMPTED = True
    try:
        from opentelemetry import trace, metrics
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
        from opentelemetry.sdk.trace.sampling import TraceIdRatioBased
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.sdk.metrics import MeterProvider
        from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
        from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
        base = endpoint.rstrip("/") if endpoint else None
        resource = Resource.create({"service.name": service_name})
        provider = TracerProvider(resource=resource, sampler=TraceIdRatioBased(sample_ratio))
        trace_exporter = OTLPSpanExporter(endpoint=f"{base}/v1/traces") if base else OTLPSpanExporter()
        provider.add_span_processor(BatchSpanProcessor(trace_exporter))
        trace.set_tracer_provider(provider)
        _OTEL_TRACE_PROVIDER = provider
        _OTEL_TRACER = trace.get_tracer("enterprise_agent_platform")
        metric_exporter = OTLPMetricExporter(endpoint=f"{base}/v1/metrics") if base else OTLPMetricExporter()
        reader = PeriodicExportingMetricReader(metric_exporter, export_interval_millis=15000)
        meter_provider = MeterProvider(resource=resource, metric_readers=[reader])
        metrics.set_meter_provider(meter_provider)
        _OTEL_METER_PROVIDER = meter_provider
        _OTEL_METER = metrics.get_meter("enterprise_agent_platform")
        _OTEL_CONFIGURED = True
        if not _OTEL_ATEXIT_REGISTERED:
            import atexit
            atexit.register(shutdown_otel)
            _OTEL_ATEXIT_REGISTERED = True
        return True
    except Exception:
        logging.getLogger("enterprise_agent.otel").exception(
            "OpenTelemetry exporter unavailable; continuing with local structured observability")
        return False


def shutdown_otel() -> None:
    """Best-effort flush on graceful shutdown; telemetry must never block business shutdown."""
    for provider in (_OTEL_METER_PROVIDER, _OTEL_TRACE_PROVIDER):
        if provider is not None:
            try:
                provider.force_flush(timeout_millis=3000)
                provider.shutdown()
            except Exception:
                logging.getLogger("enterprise_agent.otel").exception("OTel shutdown flush failed")


def _otel_instrument(name: str, kind: str, description: str):
    if _OTEL_METER is None:
        return None
    key = (name, kind)
    instrument = _OTEL_INSTRUMENTS.get(key)
    if instrument is None:
        if kind == "counter":
            instrument = _OTEL_METER.create_counter(name, description=description or name)
        else:
            instrument = _OTEL_METER.create_histogram(name, unit="s" if "duration" in name else "1",
                                                       description=description or name)
        _OTEL_INSTRUMENTS[key] = instrument
    return instrument


@contextmanager
def span(name: str, *, attributes: dict[str, Any] | None = None):
    parent = _SPAN_ID.get()
    span_id = _new_hex(16)
    token = _SPAN_ID.set(span_id)
    started = time.perf_counter()
    logger = logging.getLogger("enterprise_agent.trace")
    otel_scope = _OTEL_TRACER.start_as_current_span(name) if _OTEL_TRACER else nullcontext()
    logger.info("span.start", extra={"event": "span_start", "operation": name})
    try:
        with otel_scope:
            yield {"trace_id": _TRACE_ID.get(), "span_id": span_id, "parent_span_id": parent}
    except Exception as exc:
        logger.exception("span.error", extra={"event": "span_error", "operation": name,
                                               "error_type": type(exc).__name__})
        METRICS.inc("agent_spans_total", labels={"operation": name, "outcome": "error"})
        raise
    else:
        METRICS.inc("agent_spans_total", labels={"operation": name, "outcome": "success"})
    finally:
        METRICS.observe("agent_span_duration_seconds", time.perf_counter() - started,
                        labels={"operation": name})
        _SPAN_ID.reset(token)


class RequestContextMiddleware:
    """Pure ASGI middleware: preserves context across async calls and records failures too."""
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = {k.lower(): v for k, v in scope.get("headers", [])}
        supplied = headers.get(b"x-request-id", b"").decode("latin1")
        request_id = valid_request_id(supplied)
        scope.setdefault("state", {})["request_id"] = request_id
        traceparent = headers.get(b"traceparent", b"").decode("latin1")
        started = time.perf_counter()
        status_code = 500
        with bind_context(request_id=request_id, traceparent=traceparent):
            async def send_wrapped(message):
                nonlocal status_code
                if message["type"] == "http.response.start":
                    status_code = message["status"]
                    response_headers = list(message.get("headers", []))
                    response_headers.append((b"x-request-id", request_id.encode("ascii", "ignore")))
                    response_headers.append((b"traceparent", make_traceparent().encode()))
                    message["headers"] = response_headers
                await send(message)
            try:
                with span("http.request"):
                    await self.app(scope, receive, send_wrapped)
            except Exception:
                raise
            finally:
                route = scope.get("route")
                route_label = getattr(route, "path", "unmatched")
                method = scope.get("method", "UNKNOWN")
                METRICS.inc("http_requests_total", labels={"method": method, "route": route_label,
                             "status": str(status_code)})
                METRICS.observe("http_request_duration_seconds", time.perf_counter() - started,
                                labels={"method": method, "route": route_label})
                logging.getLogger("enterprise_agent.http").info(
                    "http_request", extra={"event": "http_request", "method": method,
                    "path": scope.get("path", ""), "status_code": status_code,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 2)})
