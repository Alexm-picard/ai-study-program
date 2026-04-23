"""OpenTelemetry setup — call configure_telemetry() once at startup."""

import logging
import os

logger = logging.getLogger(__name__)


def configure_telemetry(app) -> None:
    """Wire OTel auto-instrumentation. No-ops if OTEL_EXPORTER_OTLP_ENDPOINT is not set.

    Instruments the three hot paths:
    - FastAPI: every HTTP request gets a root span with route + status.
    - SQLAlchemy: every DB query hangs off its caller's span, with SQL text
      when ``OTEL_INSTRUMENTATION_SQLCOMMENTER_ENABLED=true``.
    - httpx: outbound calls (Cloudflare AI, Clerk JWKS, QStash) propagate
      context so distributed traces stitch across service boundaries.

    Each instrumentor is optional — if the corresponding package isn't
    installed (e.g. httpx instrumentation omitted from a slim deploy), we
    log and continue so the others still work.
    """
    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT")
    if not endpoint:
        logger.info("OTEL_EXPORTER_OTLP_ENDPOINT not set — telemetry disabled")
        return

    try:
        from opentelemetry import trace
        from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
    except ImportError as exc:
        logger.warning("OpenTelemetry SDK missing — telemetry disabled: %s", exc)
        return

    service_name = os.getenv("OTEL_SERVICE_NAME", "studyforesight-api")
    resource = Resource.create({"service.name": service_name})
    provider = TracerProvider(resource=resource)
    exporter = OTLPSpanExporter(endpoint=endpoint, insecure=True)
    provider.add_span_processor(BatchSpanProcessor(exporter))
    trace.set_tracer_provider(provider)

    _instrument_with("fastapi", _instrument_fastapi, app=app)
    _instrument_with("sqlalchemy", _instrument_sqlalchemy)
    _instrument_with("httpx", _instrument_httpx)

    logger.info("OpenTelemetry configured → %s", endpoint)


def _instrument_with(name: str, fn, **kwargs) -> None:
    """Run *fn(**kwargs)*; log and swallow ImportError so a missing
    optional instrumentor doesn't take the other ones down with it."""
    try:
        fn(**kwargs)
        logger.info("OpenTelemetry: instrumented %s", name)
    except ImportError as exc:
        logger.info(
            "OpenTelemetry: %s instrumentation skipped (package not installed): %s",
            name,
            exc,
        )
    except Exception as exc:
        # Instrumentor errors at init time are non-fatal; prefer a running
        # service without tracing over a service that won't start.
        logger.warning("OpenTelemetry: %s instrumentation failed: %s", name, exc)


def _instrument_fastapi(app) -> None:
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

    FastAPIInstrumentor.instrument_app(app)


def _instrument_sqlalchemy() -> None:
    from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor

    SQLAlchemyInstrumentor().instrument()


def _instrument_httpx() -> None:
    from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor

    HTTPXClientInstrumentor().instrument()
