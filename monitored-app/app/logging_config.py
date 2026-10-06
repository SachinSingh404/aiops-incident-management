"""One JSON application log record per completed request, written to stdout."""

import json
import logging
import sys
from datetime import datetime, timezone

from opentelemetry import trace

SERVICE_NAME = "sample-monitored-app"


def current_trace_context() -> dict[str, str | None]:
    """Return identifiers as fields so they remain searchable without high-cardinality labels."""
    span_context = trace.get_current_span().get_span_context()
    if not span_context.is_valid:
        return {"trace_id": None, "span_id": None}
    return {
        "trace_id": format(span_context.trace_id, "032x"),
        "span_id": format(span_context.span_id, "016x"),
    }


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        event = {
            "timestamp": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            "level": record.levelname,
            "service_name": SERVICE_NAME,
            **record.event,
        }
        return json.dumps(event, ensure_ascii=True, allow_nan=False)


def configure_logger() -> logging.Logger:
    logger = logging.getLogger(SERVICE_NAME)
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    return logger
