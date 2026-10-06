import asyncio
import io
import json
import logging
from datetime import datetime
from time import perf_counter
from uuid import UUID

import httpx
import pytest
from fastapi.testclient import TestClient

from app.logging_config import JsonFormatter, SERVICE_NAME
from app.main import create_app, logger


@pytest.fixture
def records():
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    logger.addHandler(handler)
    try:
        yield lambda: [json.loads(line) for line in stream.getvalue().splitlines()]
    finally:
        logger.removeHandler(handler)
        handler.close()


@pytest.fixture
def client():
    with TestClient(create_app(enable_simulations=True)) as client:
        yield client


@pytest.mark.parametrize("path,status,level,error_type", [
    ("/health", 200, "INFO", None),
    ("/api/orders", 200, "INFO", None),
    ("/simulate/error", 500, "ERROR", "RuntimeError"),
    ("/simulate/db-failure", 503, "ERROR", "SimulatedDatabaseError"),
    ("/simulate/slow?seconds=0", 200, "INFO", None),
    ("/missing", 404, "WARNING", "HTTPException"),
    ("/simulate/slow?seconds=-1", 422, "WARNING", "RequestValidationError"),
])
def test_endpoints_and_structured_logs(client, records, path, status, level, error_type):
    response = client.get(path, headers={"X-Request-ID": "test-request-123"})
    assert response.status_code == status
    assert response.headers["X-Request-ID"] == "test-request-123"
    event, = records()
    assert datetime.fromisoformat(event["timestamp"]).tzinfo is not None
    assert event["service_name"] == SERVICE_NAME
    assert event["level"] == level
    assert event["request_path"] == path.split("?")[0]
    assert event["http_status"] == status
    assert event["request_id"] == "test-request-123"
    assert event["duration_ms"] >= 0
    if error_type:
        assert event["error"]["type"] == error_type
        assert event["error"]["message"]
    else:
        assert "error" not in event


def test_orders_are_explicitly_synthetic(client):
    response = client.get("/api/orders")
    assert response.json() == {"simulated": True, "orders": [{"id": "sample-order-001", "status": "completed"}]}


@pytest.mark.parametrize("candidate", [None, "bad id", "x" * 65, "bad\nvalue"])
def test_invalid_or_absent_request_id_is_replaced(client, candidate):
    headers = {} if candidate is None else {"X-Request-ID": candidate}
    first = client.get("/health", headers=headers).headers["X-Request-ID"]
    second = client.get("/health", headers=headers).headers["X-Request-ID"]
    assert UUID(first).version == 4
    assert first != second


@pytest.mark.parametrize("value", ["-1", "10.01", "nan", "inf", "not-a-number"])
def test_invalid_delay_rejected(client, value):
    assert client.get(f"/simulate/slow?seconds={value}").status_code == 422


def test_failure_routes_disabled_by_default(monkeypatch):
    monkeypatch.delenv("ENABLE_FAILURE_SIMULATIONS", raising=False)
    with TestClient(create_app()) as client:
        for route in ["error", "slow", "db-failure"]:
            assert client.get(f"/simulate/{route}").status_code == 404
        assert client.get("/health").status_code == 200
        assert client.get("/api/orders").status_code == 200


def test_environment_enables_simulations(monkeypatch):
    monkeypatch.setenv("ENABLE_FAILURE_SIMULATIONS", "true")
    with TestClient(create_app()) as client:
        assert client.get("/simulate/error").status_code == 500


def test_unexpected_error_sanitized_and_correlated(records):
    application = create_app()

    @application.get("/unexpected")
    async def unexpected():
        raise ValueError("internal diagnostic")

    with TestClient(application) as client:
        response = client.get("/unexpected")
    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}
    event, = records()
    assert event["request_id"] == response.headers["X-Request-ID"]
    assert event["error"] == {"type": "ValueError", "message": "internal diagnostic"}


def test_method_not_allowed_is_logged(client, records):
    response = client.post("/health")
    assert response.status_code == 405
    assert "GET" in response.headers["allow"]
    assert records()[0]["http_status"] == 405


def test_slow_request_does_not_block_health_or_mix_request_ids(records):
    async def scenario():
        transport = httpx.ASGITransport(app=create_app(enable_simulations=True))
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            start = perf_counter()
            slow = asyncio.create_task(client.get("/simulate/slow?seconds=0.15", headers={"X-Request-ID": "slow"}))
            await asyncio.sleep(0.01)
            health = await client.get("/health", headers={"X-Request-ID": "health"})
            assert not slow.done()
            assert health.headers["X-Request-ID"] == "health"
            response = await slow
            assert response.headers["X-Request-ID"] == "slow"
            assert perf_counter() - start >= 0.15
    asyncio.run(scenario())
    assert {e["request_id"] for e in records()} == {"slow", "health"}
