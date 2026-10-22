"""FastAPI application entry point."""

from contextlib import asynccontextmanager
import re
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from app.metrics import install_metrics
from fastapi.middleware.cors import CORSMiddleware
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor

from app.api.router import API_VERSION, router
from app.core.config import Settings
from app.db.config import create_database_engine
from app.logging_config import configure_logger, current_trace_context
from app.telemetry import OpenTelemetryMiddleware, create_tracer_provider

logger = configure_logger()
_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings if settings is not None else Settings()
    tracer_provider = create_tracer_provider(
        service_name="backend",
        environment=settings.app_env,
        traces_endpoint=settings.otel_exporter_otlp_traces_endpoint,
    )
    @asynccontextmanager
    async def lifespan(application: FastAPI):
        engine = create_database_engine(settings)
        application.state.engine = engine
        application.state.sqlalchemy_instrumented = False
        if engine is not None:
            SQLAlchemyInstrumentor().instrument(
                engine=engine,
                tracer_provider=application.state.tracer_provider,
            )
            application.state.sqlalchemy_instrumented = True
        try:
            yield
        finally:
            if application.state.sqlalchemy_instrumented:
                SQLAlchemyInstrumentor().uninstrument()
            if engine is not None:
                engine.dispose()
            application.state.tracer_provider.shutdown()

    application = FastAPI(
        title=settings.app_name,
        version=API_VERSION,
        lifespan=lifespan,
        telemetry={
            "tracing": False,
            "metrics": False,
            "logs": False,
            "auto_configure": False,
        },
    )
    if settings.backend_cors_origins:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=settings.backend_cors_origins,
            allow_methods=["GET", "POST", "PATCH"],
            allow_headers=["Content-Type"],
            allow_credentials=False,
        )
    application.state.settings = settings
    application.state.tracer_provider = tracer_provider
    application.include_router(router)

    @application.middleware("http")
    async def request_logging(request: Request, call_next):
        supplied_request_id = request.headers.get("X-Request-ID")
        request_id = supplied_request_id if supplied_request_id and _REQUEST_ID.fullmatch(supplied_request_id) else str(uuid4())
        request.state.request_id = request_id
        request.state.error = None
        started = perf_counter()
        try:
            response = await call_next(request)
        except Exception as exc:
            request.state.error = {"type": type(exc).__name__, "message": "Unhandled request error"}
            logger.exception("request_failed", extra={"event": {**request.state.error, "request_path": request.url.path}})
            response = JSONResponse(status_code=500, content={"detail": "Internal server error"})
        response.headers["X-Request-ID"] = request_id
        status = response.status_code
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
        logger.log(
            40 if status >= 500 else 30 if status >= 400 else 20,
            "request_completed",
            extra={"event": event},
        )
        return response

    install_metrics(application, "backend")
    application.add_middleware(OpenTelemetryMiddleware, tracer_provider=tracer_provider)
    return application


app = create_app()
