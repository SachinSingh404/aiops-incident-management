"""Database tests create tables exclusively through Alembic migrations."""

from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import IntegrityError, OperationalError

from app.core.config import Settings
from app.db.config import SessionLocal, create_database_engine
from app.db.session import get_db
from app.main import create_app
from app.modules.incidents.models import Incident, IncidentEvent


def migration_config():
    return Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))


@pytest.fixture
def database(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'test.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    command.upgrade(migration_config(), "head")
    engine = create_database_engine(Settings(_env_file=None))
    try:
        yield url, engine
    finally:
        engine.dispose()


def test_session_and_incident_defaults(database):
    _, engine = database
    with SessionLocal(bind=engine) as session:
        incident = Incident(title="API unavailable", source="test")
        session.add(incident)
        session.commit()
        session.refresh(incident)
        assert incident.id > 0
        assert incident.description is None
        assert incident.status == "open"
        assert incident.severity == "medium"
        assert incident.created_at is not None
        assert incident.updated_at is not None
        incident.updated_at = datetime(2000, 1, 1, tzinfo=timezone.utc)
        session.commit()
        incident.title = "API recovered"
        session.commit()
        session.refresh(incident)
        assert incident.updated_at.year > 2000
    with SessionLocal(bind=engine) as session:
        assert session.scalar(select(Incident)).title == "API recovered"


@pytest.mark.parametrize("values", [
    {"source": "test"},
    {"title": "failure"},
    {"title": " ", "source": "test"},
    {"title": "failure", "source": " "},
    {"title": "failure", "source": "test", "status": ""},
    {"title": "failure", "source": "test", "severity": ""},
])
def test_incident_constraints(database, values):
    with SessionLocal(bind=database[1]) as session:
        session.add(Incident(**values))
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()
        assert session.scalar(select(Incident)) is None


def test_server_defaults_for_sql_insert(database):
    with database[1].begin() as connection:
        connection.execute(text("INSERT INTO incidents (title, source) VALUES ('failure', 'test')"))
        row = connection.execute(text("SELECT status, severity, created_at, updated_at FROM incidents")).one()
        assert row.status == "open"
        assert row.severity == "medium"
        assert row.created_at and row.updated_at


@pytest.mark.parametrize("fail", [False, True])
def test_dependency_closes_and_rolls_back(database, fail):
    engine = database[1]
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(engine=engine)))
    dependency = get_db(request)
    session = next(dependency)
    session.add(Incident(title="uncommitted", source="test"))
    session.flush()
    if fail:
        with pytest.raises(RuntimeError):
            dependency.throw(RuntimeError("request failed"))
    else:
        with pytest.raises(StopIteration):
            next(dependency)
    assert not session.in_transaction()
    assert engine.pool.checkedout() == 0
    with SessionLocal(bind=engine) as check:
        assert check.scalar(select(Incident)) is None


def test_database_health(database):
    application = create_app(Settings(_env_file=None, database_url=database[0]))
    with TestClient(application) as client:
        response = client.get("/api/v1/health/database")
        assert response.status_code == 200
        assert response.json() == {"status": "healthy"}
        assert application.state.engine.pool.checkedout() == 0
        assert client.get("/api/v1/health").status_code == 200


def test_database_unconfigured():
    with TestClient(create_app(Settings(_env_file=None))) as client:
        response = client.get("/api/v1/health/database")
        assert response.status_code == 503
        assert response.json() == {"status": "unhealthy"}
        assert client.get("/api/v1/health").status_code == 200


def test_database_connection_failure(tmp_path):
    # SQLite cannot open a file in a missing directory: a real connection failure.
    url = f"sqlite:///{tmp_path / 'missing' / 'unavailable.db'}"
    with TestClient(create_app(Settings(_env_file=None, database_url=url))) as client:
        response = client.get("/api/v1/health/database")
        assert response.status_code == 503
        assert response.json() == {"status": "unhealthy"}
        assert str(tmp_path) not in response.text
        assert client.get("/api/v1/health").status_code == 200


def test_connection_error_details_are_not_exposed():
    application = create_app(Settings(_env_file=None))
    db = Mock()
    db.execute.side_effect = OperationalError("SELECT 1", {}, Exception("private-password"))
    application.dependency_overrides[get_db] = lambda: db
    with TestClient(application) as client:
        response = client.get("/api/v1/health/database")
        assert response.status_code == 503
        assert response.json() == {"status": "unhealthy"}
        assert "private-password" not in response.text


def test_engine_disposed_on_shutdown(database, monkeypatch):
    application = create_app(Settings(_env_file=None, database_url=database[0]))
    with TestClient(application):
        engine = application.state.engine
        dispose = Mock(wraps=engine.dispose)
        monkeypatch.setattr(engine, "dispose", dispose)
    dispose.assert_called_once()


def test_migration_round_trip_and_metadata(database):
    config = migration_config()
    command.check(config)
    assert "incidents" in inspect(database[1]).get_table_names()
    assert "incident_events" in inspect(database[1]).get_table_names()
    command.downgrade(config, "base")
    assert "incidents" not in inspect(database[1]).get_table_names()
    assert "incident_events" not in inspect(database[1]).get_table_names()
    command.upgrade(config, "head")
    command.check(config)


def test_incident_events_reference_incidents(database):
    with SessionLocal(bind=database[1]) as session:
        incident = Incident(title="API unavailable", source="test")
        session.add(incident)
        session.flush()
        session.add(IncidentEvent(incident_id=incident.id, event_type="note", message="Investigation started"))
        session.commit()
        assert session.scalar(select(IncidentEvent)).incident_id == incident.id
