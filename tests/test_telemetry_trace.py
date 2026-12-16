import pytest
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode

from app import telemetry


def test_provider_failure_span_links_to_request_and_omits_exception_text(monkeypatch):
    provider = TracerProvider()
    memory = InMemorySpanExporter()
    provider.add_span_processor(SimpleSpanProcessor(memory))
    monkeypatch.setattr(telemetry, "_tracer", provider.get_tracer("test"))
    try:
        with telemetry.stage("request") as parent:
            parent.set_attribute("gateway.request_id", "fixture-request-id")
            with (
                pytest.raises(RuntimeError),
                telemetry.stage("generate", provider_call=True),
            ):
                raise RuntimeError("private provider diagnostics")
        child, root = memory.get_finished_spans()
        assert root.attributes["gateway.request_id"] == "fixture-request-id"
        assert child.parent is not None and root.context is not None
        assert child.parent.trace_id == root.context.trace_id
        assert child.parent.span_id == root.context.span_id
        assert child.status.status_code == StatusCode.ERROR
        assert not child.events
        assert "private provider diagnostics" not in repr(child.attributes)
    finally:
        provider.shutdown()
