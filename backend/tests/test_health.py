"""HTTP contract and error behavior for the backend foundation."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app, logger


@pytest.fixture
def client():
    application = create_app(Settings(_env_file=None, app_name="Test AIOps"))
    with TestClient(application) as test_client:
        yield test_client


def test_health_response(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/json"
    assert response.json() == {
        "application_name": "Test AIOps",
        "status": "ok",
        "api_version": "v1",
    }


def test_health_is_documented(client):
    schema = client.get("/openapi.json").json()
    assert "/api/v1/health" in schema["paths"]
    assert schema["info"]["version"] == "v1"


def test_unknown_route(client):
    response = client.get("/api/v1/missing")
    assert response.status_code == 404
    assert response.json() == {"detail": "Not Found"}


def test_unsupported_method(client):
    response = client.post("/api/v1/health")
    assert response.status_code == 405
    assert "GET" in response.headers["allow"]


def test_environment_configuration(monkeypatch):
    monkeypatch.setenv("APP_NAME", "Configured AIOps")
    with TestClient(create_app(Settings(_env_file=None))) as client:
        assert client.get("/api/v1/health").json()["application_name"] == "Configured AIOps"


def test_dotenv_configuration_and_environment_precedence(tmp_path, monkeypatch):
    monkeypatch.delenv("APP_NAME", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text('APP_NAME="File AIOps"\n')
    assert Settings(_env_file=env_file).app_name == "File AIOps"
    monkeypatch.setenv("APP_NAME", "Environment AIOps")
    assert Settings(_env_file=env_file).app_name == "Environment AIOps"


def test_unexpected_errors_do_not_expose_details(caplog):
    application = create_app(Settings(_env_file=None))

    @application.get("/test-error")
    async def fail():
        raise RuntimeError("internal diagnostic")

    # Attach pytest's handler directly because the application logger does not
    # propagate records to avoid duplicate JSON lines in container logs.
    logger.addHandler(caplog.handler)
    try:
        with TestClient(application, raise_server_exceptions=False) as client:
            response = client.get("/test-error")
    finally:
        logger.removeHandler(caplog.handler)
    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}
    assert any(
        getattr(record, "event", {}).get("type") == "RuntimeError" and record.exc_info
        for record in caplog.records
    )


def test_invalid_request_id_is_replaced(client):
    response = client.get("/api/v1/health", headers={"X-Request-ID": "x" * 5000})
    assert response.status_code == 200
    assert len(response.headers["X-Request-ID"]) == 36


def test_health_without_database(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    settings = Settings(_env_file=None)
    assert settings.database_url is None
    with TestClient(create_app(settings)) as client:
        assert client.get("/api/v1/health").status_code == 200
