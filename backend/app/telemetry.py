"""OpenTelemetry setup kept local to the backend application boundary."""

from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry import propagate
from opentelemetry.trace import SpanKind, Status, StatusCode
from opentelemetry.sdk.resources import SERVICE_NAME, Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor


def create_tracer_provider(*, service_name: str, environment: str, traces_endpoint: str | None) -> TracerProvider:
    """Build an application-owned provider for FastAPI's native telemetry support."""
    provider = TracerProvider(
        resource=Resource.create(
            {
                SERVICE_NAME: service_name,
                "deployment.environment.name": environment,
            }
        )
    )
    if traces_endpoint:
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=traces_endpoint)))

    return provider


class OpenTelemetryMiddleware:
    """Minimal ASGI HTTP instrumentation compatible with the current FastAPI runtime."""

    def __init__(self, app, *, tracer_provider: TracerProvider) -> None:
        self.app = app
        self.tracer = tracer_provider.get_tracer("aiops.fastapi")

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http" or scope.get("path") == "/metrics":
            await self.app(scope, receive, send)
            return

        headers = {key.decode("latin-1"): value.decode("latin-1") for key, value in scope["headers"]}
        context = propagate.extract(headers)
        method = scope.get("method", "HTTP")
        with self.tracer.start_as_current_span(
            f"HTTP {method}", context=context, kind=SpanKind.SERVER
        ) as span:
            span.set_attribute("http.request.method", method)

            async def traced_send(message) -> None:
                if message["type"] == "http.response.start":
                    status = message["status"]
                    span.set_attribute("http.response.status_code", status)
                    if status >= 500:
                        span.set_status(Status(StatusCode.ERROR))
                await send(message)

            try:
                await self.app(scope, receive, traced_send)
            except Exception as exc:
                span.record_exception(exc)
                span.set_status(Status(StatusCode.ERROR, str(exc)))
                raise
            finally:
                route = scope.get("route")
                if route is not None and getattr(route, "path", None):
                    span.update_name(f"{method} {route.path}")
                    span.set_attribute("http.route", route.path)
