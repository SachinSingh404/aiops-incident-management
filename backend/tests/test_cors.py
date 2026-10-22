"""Explicit browser origin policy for the Angular development frontend."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.fixture
def client():
    settings = Settings(_env_file=None, backend_cors_origins=["http://localhost:4200"])
    with TestClient(create_app(settings)) as client:
        yield client


def test_allowed_origin(client):
    response = client.get("/api/v1/health", headers={"Origin": "http://localhost:4200"})
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:4200"
    assert "access-control-allow-credentials" not in response.headers


def test_disallowed_origin(client):
    response = client.get("/api/v1/health", headers={"Origin": "https://untrusted.example"})
    assert "access-control-allow-origin" not in response.headers


@pytest.mark.parametrize("origin, method, status", [
    ("http://localhost:4200", "GET", 200),
    ("https://untrusted.example", "GET", 400),
    ("http://localhost:4200", "POST", 200),
    ("http://localhost:4200", "PATCH", 200),
])
def test_preflight(client, origin, method, status):
    response = client.options("/api/v1/health", headers={
        "Origin": origin,
        "Access-Control-Request-Method": method,
        "Access-Control-Request-Headers": "Content-Type",
    })
    assert response.status_code == status


def test_cors_disabled_by_default(monkeypatch):
    monkeypatch.delenv("BACKEND_CORS_ORIGINS", raising=False)
    with TestClient(create_app(Settings(_env_file=None))) as client:
        response = client.get("/api/v1/health", headers={"Origin": "http://localhost:4200"})
        assert "access-control-allow-origin" not in response.headers


def test_cors_environment_configuration(monkeypatch):
    monkeypatch.setenv("BACKEND_CORS_ORIGINS", '["http://localhost:4200"]')
    assert Settings(_env_file=None).backend_cors_origins == ["http://localhost:4200"]
