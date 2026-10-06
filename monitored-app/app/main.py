"""Independent local-only sample service for controlled failure generation."""

import asyncio
import logging
import os
import re
from contextlib import asynccontextmanager
from time import perf_counter
from typing import Annotated
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from app.metrics import install_metrics
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.logging_config import SERVICE_NAME, configure_logger, current_trace_context
from app.telemetry import OpenTelemetryMiddleware, create_tracer_provider

logger = configure_logger()
REQUEST_ID_PATTERN = re.compile(r"[A-Za-z0-9._-]{1,64}")


class SimulatedDatabaseError(ConnectionError):
    """Synthetic failure: no database connection is attempted."""


def create_app(enable_simulations: bool | None = None) -> FastAPI:
    if enable_simulations is None:
        enable_simulations = os.getenv("ENABLE_FAILURE_SIMULATIONS", "false").lower() == "true"
    tracer_provider = create_tracer_provider(
        service_name=SERVICE_NAME,
        environment=os.getenv("APP_ENV", "development"),
        traces_endpoint=os.getenv("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT") or None,
    )

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        try:
            yield
        finally:
            application.state.tracer_provider.shutdown()

    application = FastAPI(
        title="Sample Monitored Application",
        description="Local development only. Orders are synthetic; failure routes require explicit opt-in.",
        version="0.1.0",
        lifespan=lifespan,
        telemetry={
            "tracing": False,
            "metrics": False,
            "logs": False,
            "auto_configure": False,
        },
    )

    @application.middleware("http")
    async def request_context(request: Request, call_next):
        candidate = request.headers.get("X-Request-ID", "")
        request_id = candidate if REQUEST_ID_PATTERN.fullmatch(candidate) else str(uuid4())
        request.state.request_id = request_id
        request.state.error = None
        started = perf_counter()
        try:
            response = await call_next(request)
        except Exception as exc:
            request.state.error = {"type": type(exc).__name__, "message": str(exc)}
            response = JSONResponse(status_code=500, content={"detail": "Internal server error"})
        response.headers["X-Request-ID"] = request_id
        status = response.status_code
        level = logging.ERROR if status >= 500 else logging.WARNING if status >= 400 else logging.INFO
        event = {
            "request_path": request.url.path,
            "http_status": status,
            "request_id": request_id,
            "method": request.method,
            "duration_ms": round((perf_counter() - started) * 1000, 3),
            **current_trace_context(),
        }
        if request.state.error is not None:
            event["error"] = request.state.error
        logger.log(level, "request_completed", extra={"event": event})
        return response

    @application.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        request.state.error = {"type": "HTTPException", "message": str(exc.detail)}
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail}, headers=exc.headers)

    @application.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        # Avoid logging query values, headers, or bodies and handle non-finite input safely.
        request.state.error = {"type": "RequestValidationError", "message": "Invalid request parameters"}
        return JSONResponse(status_code=422, content={"detail": "Invalid request parameters"})

    @application.exception_handler(SimulatedDatabaseError)
    async def database_error(request: Request, exc: SimulatedDatabaseError):
        request.state.error = {"type": type(exc).__name__, "message": str(exc)}
        return JSONResponse(status_code=503, content={"detail": "Simulated database connection failure", "simulated": True})

    def require_simulations():
        if not enable_simulations:
            raise HTTPException(status_code=404, detail="Failure simulations are disabled")

    @application.get("/health")
    async def health():
        return {"status": "ok", "service_name": SERVICE_NAME}

    @application.get("/api/orders")
    async def orders():
        return {"simulated": True, "orders": [{"id": "sample-order-001", "status": "completed"}]}

    @application.get("/simulate/error", dependencies=[Depends(require_simulations)], tags=["local simulation"])
    async def simulate_error():
        """Raise an intentional exception to exercise the HTTP 500 handling path."""
        raise RuntimeError("Simulated application failure")

    @application.get("/simulate/slow", dependencies=[Depends(require_simulations)], tags=["local simulation"])
    async def simulate_slow(seconds: Annotated[float, Query(ge=0, le=10, allow_inf_nan=False)] = 1.0):
        """Non-blocking delay of 0–10 seconds; local development only."""
        await asyncio.sleep(seconds)
        return {"simulated": True, "delay_seconds": seconds, "status": "ok"}

    @application.get("/simulate/db-failure", dependencies=[Depends(require_simulations)], tags=["local simulation"])
    async def simulate_database_failure():
        """Simulate a dependency outage without touching a real database."""
        raise SimulatedDatabaseError("Simulated database connection refused")

    application.state.tracer_provider = tracer_provider
    install_metrics(application, "monitored-app")
    application.add_middleware(OpenTelemetryMiddleware, tracer_provider=tracer_provider)
    return application


app = create_app()
