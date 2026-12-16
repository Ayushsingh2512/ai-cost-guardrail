"""Bounded metrics and optional OTLP spans for the gateway."""

from contextlib import contextmanager
from time import perf_counter

from opentelemetry import trace
from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram

registry = CollectorRegistry()
requests = Counter(
    "gateway_requests_total", "HTTP responses", ["route", "status"], registry=registry
)
latency = Histogram(
    "gateway_request_seconds", "HTTP latency", ["route", "status"], registry=registry
)
provider_latency = Histogram(
    "gateway_provider_seconds",
    "Provider call latency",
    ["operation"],
    registry=registry,
)
provider_errors = Counter(
    "gateway_provider_errors_total",
    "Provider call failures",
    ["operation"],
    registry=registry,
)
budget_rejections = Counter(
    "gateway_budget_rejections_total",
    "Reservations rejected by budget",
    registry=registry,
)
rate_rejections = Counter(
    "gateway_rate_rejections_total", "Rate limiter rejections", registry=registry
)
rag_latency = Histogram(
    "gateway_rag_stage_seconds", "RAG stage latency", ["stage"], registry=registry
)

_tracer = trace.NoOpTracer()


def configure(endpoint: str):
    global _tracer
    if not endpoint:
        return
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    provider = TracerProvider(
        resource=Resource.create({"service.name": "ai-cost-guardrail"})
    )
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint)))
    _tracer = provider.get_tracer(__name__)


@contextmanager
def stage(name: str, *, provider_call: bool = False, rag: bool = False):
    started = perf_counter()
    # Never attach exception messages, text, API keys or identifiers as labels.
    with _tracer.start_as_current_span(
        name, record_exception=False, set_status_on_exception=False
    ) as span:
        try:
            yield span
        except Exception:
            span.set_status(trace.StatusCode.ERROR)
            if provider_call:
                provider_errors.labels(name).inc()
            raise
        finally:
            elapsed = perf_counter() - started
            if provider_call:
                provider_latency.labels(name).observe(elapsed)
            if rag:
                rag_latency.labels(name).observe(elapsed)


def reservation_snapshot(statuses, outcomes):
    # Durable ledger counts include every worker and do not depend on which
    # process happens to answer the scrape.
    snapshot = CollectorRegistry()
    status_gauge = Gauge(
        "gateway_reservations", "Current ledger rows", ["state"], registry=snapshot
    )
    outcome_gauge = Gauge(
        "gateway_reconciliations",
        "Recovery markers in the ledger",
        ["outcome"],
        registry=snapshot,
    )
    for status, count in statuses:
        status_gauge.labels(status).set(count)
    for outcome, count in outcomes:
        outcome_gauge.labels(outcome).set(count)
    return snapshot
