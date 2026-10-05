"""Bounded-label HTTP metrics with a registry owned by each app instance.

Kept local to each independently built service; neither service imports the other.
"""

from time import perf_counter

from fastapi import FastAPI, Response
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Counter, Gauge, Histogram, generate_latest
from starlette.types import ASGIApp, Message, Receive, Scope, Send

METHODS = frozenset({"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "TRACE", "CONNECT"})


class MetricsMiddleware:
    def __init__(self, app: ASGIApp, service: str, requests: Counter,
                 errors: Counter, duration: Histogram):
        self.app = app
        self.service = service
        self.requests = requests
        self.errors = errors
        self.duration = duration

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http" or scope["path"].rstrip("/") == "/metrics":
            await self.app(scope, receive, send)
            return
        method = scope["method"] if scope["method"] in METHODS else "OTHER"
        status = 500  # Includes unhandled failures before a response is started.
        started = perf_counter()

        async def capture_status(message: Message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, capture_status)
        finally:
            status_code = str(status) if 100 <= status <= 599 else "OTHER"
            labels = (self.service, method, status_code)
            self.requests.labels(*labels).inc()
            self.duration.labels(*labels).observe(perf_counter() - started)
            if 400 <= status <= 599:
                self.errors.labels(*labels).inc()


def install_metrics(application: FastAPI, service: str) -> None:
    registry = CollectorRegistry()
    labels = ("service", "method", "status_code")
    requests = Counter("aiops_http_requests_total", "Completed HTTP requests excluding metrics scrapes", labels, registry=registry)
    errors = Counter("aiops_http_errors_total", "HTTP responses with 4xx or 5xx status", labels, registry=registry)
    duration = Histogram(
        "aiops_http_request_duration_seconds", "Time to complete the HTTP response", labels,
        buckets=(.005, .01, .025, .05, .1, .25, .5, 1, 2.5, 5, 10, 15), registry=registry,
    )
    available = Gauge("aiops_service_available", "Process exposes metrics; use Prometheus up to detect outages", ("service",), registry=registry)
    available.labels(service).set(1)

    @application.get("/metrics", include_in_schema=False)
    def metrics():
        return Response(generate_latest(registry), headers={"Content-Type": CONTENT_TYPE_LATEST})

    application.add_middleware(
        MetricsMiddleware, service=service, requests=requests, errors=errors, duration=duration
    )
