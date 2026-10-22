"""Verify metric semantics, bounded labels, and per-application isolation."""

import asyncio

from fastapi.testclient import TestClient
from prometheus_client.parser import text_string_to_metric_families

from app.main import create_app
from app.core.config import Settings


def application():
    return create_app(Settings(_env_file=None, database_url=None))


def samples(client):
    response = client.get("/metrics")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    return [sample for family in text_string_to_metric_families(response.text) for sample in family.samples]


def value(client, name, **labels):
    return sum(s.value for s in samples(client) if s.name == name and all(s.labels.get(k) == v for k, v in labels.items()))


def test_success_errors_and_bounded_labels():
    app = application()

    @app.get("/metrics-test-failure")
    async def failure():
        raise RuntimeError("private diagnostic")

    with TestClient(app, raise_server_exceptions=False) as client:
        assert client.get("/api/v1/health").status_code == 200
        assert client.get("/unknown-user-abc?secret=query", headers={"X-Request-ID": "private-request-id"}).status_code == 404
        assert client.get("/unknown-user-def").status_code == 404
        assert client.get("/metrics-test-failure").status_code == 500
        assert client.request("CUSTOM123", "/api/v1/health").status_code == 405
        assert value(client, "aiops_http_requests_total", service="backend", method="GET", status_code="200") == 1
        assert value(client, "aiops_http_errors_total", status_code="404") == 2
        assert value(client, "aiops_http_errors_total", status_code="500") == 1
        assert value(client, "aiops_http_requests_total", method="OTHER", status_code="405") == 1
        assert value(client, "aiops_service_available", service="backend") == 1
        for sample in samples(client):
            assert set(sample.labels) <= {"service", "method", "status_code", "le"}
            assert sample.labels.get("service") == "backend"
        text = client.get("/metrics").text
        for private in ["unknown-user", "private-request-id", "CUSTOM123", "query", "private diagnostic"]:
            assert private not in text


def test_scrapes_do_not_count_and_registries_are_isolated():
    with TestClient(application()) as first:
        first.get("/api/v1/health")
        assert first.get("/metrics").text == first.get("/metrics").text
        assert value(first, "aiops_http_requests_total") == 1
        with TestClient(application()) as second:
            assert value(second, "aiops_http_requests_total") == 0


def test_histogram_records_full_request_duration():
    app = application()

    @app.get("/metrics-test-delay")
    async def delay():
        await asyncio.sleep(.05)
        return {"ok": True}

    with TestClient(app) as client:
        assert client.get("/metrics-test-delay").status_code == 200
        assert value(client, "aiops_http_request_duration_seconds_count") == 1
        assert value(client, "aiops_http_request_duration_seconds_sum") >= .05
        assert value(client, "aiops_http_request_duration_seconds_bucket", le="0.025") == 0
        assert value(client, "aiops_http_request_duration_seconds_bucket", le="+Inf") == 1
