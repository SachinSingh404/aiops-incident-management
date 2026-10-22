"""HTTP tests for the initial persistence-backed incident API."""

from pathlib import Path
from unittest.mock import ANY

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def migration_config() -> Config:
    return Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))


@pytest.fixture
def client(tmp_path, monkeypatch):
    database_url = f"sqlite:///{tmp_path / 'incidents.db'}"
    monkeypatch.setenv("DATABASE_URL", database_url)
    command.upgrade(migration_config(), "head")
    with TestClient(create_app(Settings(_env_file=None, database_url=database_url))) as test_client:
        yield test_client


def create(client: TestClient, **overrides):
    requested_status = overrides.pop("status", "open")
    payload = {
        "title": "Database connection failure",
        "description": "The application cannot reach its database.",
        "source": "manual-test",
        **overrides,
    }
    response = client.post("/api/v1/incidents", json=payload)
    if response.status_code != 201 or requested_status == "open":
        return response
    incident_id = response.json()["id"]
    if requested_status == "investigating":
        return client.patch(f"/api/v1/incidents/{incident_id}", json={"status": "investigating"})
    resolved = client.post(
        f"/api/v1/incidents/{incident_id}/resolve",
        json={"resolved_by": "Test operator", "resolution_note": "Created as a terminal test fixture."},
    )
    if requested_status == "resolved":
        return resolved
    assert requested_status == "closed"
    return client.post(
        f"/api/v1/incidents/{incident_id}/close",
        json={"closed_by": "Test operator", "note": "Closed test fixture."},
    )


def test_create_list_and_get_incident(client):
    created = create(client, severity="critical")
    assert created.status_code == 201
    incident = created.json()
    assert incident["id"] > 0
    assert incident["status"] == "open"
    assert incident["severity"] == "critical"
    assert incident["created_at"]

    listed = client.get("/api/v1/incidents")
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [incident["id"]]

    fetched = client.get(f"/api/v1/incidents/{incident['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["title"] == "Database connection failure"


def test_incident_validation_and_not_found(client):
    invalid = create(client, title=" ")
    assert invalid.status_code == 422
    assert client.get("/api/v1/incidents/9999").status_code == 404


def test_dashboard_summary(client):
    create(client, title="Critical active", severity="critical")
    create(client, title="Resolved", status="resolved", severity="high")
    create(client, title="Closed", status="closed")

    response = client.get("/api/v1/incidents/summary")
    assert response.status_code == 200
    assert response.json() == {
        "active_count": 1,
        "acknowledged_active_count": 0,
        "unacknowledged_active_count": 1,
        "critical_count": 1,
        "resolved_count": 1,
        "active_incidents": [
            {
                "id": 1,
                "title": "Critical active",
                "description": "The application cannot reach its database.",
                "status": "open",
                "severity": "critical",
                "source": "manual-test",
                    "assignee": None,
                    "acknowledged_at": None,
                    "resolved_at": None,
                    "resolved_by": None,
                    "resolution_note": None,
                "created_at": ANY,
                "updated_at": ANY,
            }
        ],
        "recent_incidents": ANY,
    }


def test_list_incidents_can_filter_by_status_and_severity(client):
    high_open = create(client, title="High open", severity="high").json()
    create(client, title="Critical resolved", severity="critical", status="resolved")

    response = client.get("/api/v1/incidents", params={"status": "open", "severity": "high"})

    assert response.status_code == 200
    assert [incident["id"] for incident in response.json()] == [high_open["id"]]


def test_paginated_incident_workspace_filters_search_and_acknowledgement(client):
    unacknowledged = create(client, title="Checkout errors", source="prometheus", severity="high").json()
    acknowledged = create(client, title="Database latency", source="manual", severity="medium").json()
    client.post(f"/api/v1/incidents/{acknowledged['id']}/acknowledge", json={"assignee": "Local on-call"})

    response = client.get(
        "/api/v1/incidents/page",
        params={"search": "database", "assignee": "on-call", "acknowledged": "true", "sort": "created_at", "direction": "asc"},
    )

    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["id"] == acknowledged["id"]
    assert unacknowledged["id"] != acknowledged["id"]


def test_update_incident_status_and_severity(client):
    incident = create(client, severity="medium").json()

    response = client.patch(
        f"/api/v1/incidents/{incident['id']}",
        json={"status": "investigating", "severity": "high"},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "investigating"
    assert response.json()["severity"] == "high"


def test_update_rejects_invalid_status_transition_and_missing_incident(client):
    incident = create(client, status="closed").json()

    invalid_transition = client.patch(
        f"/api/v1/incidents/{incident['id']}", json={"status": "investigating"}
    )
    missing = client.patch("/api/v1/incidents/9999", json={"severity": "high"})

    assert invalid_transition.status_code == 409
    assert missing.status_code == 404


def test_acknowledge_assigns_an_active_incident_and_records_timeline(client):
    incident = create(client).json()

    acknowledged = client.post(f"/api/v1/incidents/{incident['id']}/acknowledge", json={"assignee": "Local on-call"})
    events = client.get(f"/api/v1/incidents/{incident['id']}/events")

    assert acknowledged.status_code == 200
    assert acknowledged.json()["assignee"] == "Local on-call"
    assert acknowledged.json()["acknowledged_at"] is not None
    assert events.json()[0]["event_type"] == "acknowledged"
    assert events.json()[0]["new_value"] == "Local on-call"


def test_acknowledge_rejects_terminal_incidents(client):
    incident = create(client, status="resolved").json()

    response = client.post(f"/api/v1/incidents/{incident['id']}/acknowledge", json={"assignee": "Local on-call"})

    assert response.status_code == 409


def test_resolution_requires_a_note_and_reopening_reason_is_recorded(client):
    incident = create(client, status="investigating").json()

    direct_update = client.patch(f"/api/v1/incidents/{incident['id']}", json={"status": "resolved"})
    resolved = client.post(
        f"/api/v1/incidents/{incident['id']}/resolve",
        json={"resolved_by": "Local on-call", "resolution_note": "Restarted the local dependency and verified health checks."},
    )
    reopened = client.post(
        f"/api/v1/incidents/{incident['id']}/reopen",
        json={"reason": "The same error returned during verification."},
    )
    events = client.get(f"/api/v1/incidents/{incident['id']}/events")

    assert direct_update.status_code == 422
    assert resolved.status_code == 200
    assert resolved.json()["status"] == "resolved"
    assert resolved.json()["resolved_by"] == "Local on-call"
    assert resolved.json()["resolution_note"].startswith("Restarted")
    assert resolved.json()["resolved_at"] is not None
    assert reopened.status_code == 200
    assert reopened.json()["status"] == "open"
    assert reopened.json()["resolved_at"] is None
    assert reopened.json()["resolution_note"] is None
    assert [event["event_type"] for event in events.json()[:2]] == ["reopened", "resolved"]


def test_incident_events_include_manual_notes_and_triage_history(client):
    incident = create(client).json()

    note = client.post(
        f"/api/v1/incidents/{incident['id']}/events",
        json={
            "message": "Database timeout observed in the application logs.",
            "request_id": "request-123",
            "trace_id": "0123456789abcdef0123456789abcdef",
        },
    )
    update = client.patch(f"/api/v1/incidents/{incident['id']}", json={"status": "investigating"})
    events = client.get(f"/api/v1/incidents/{incident['id']}/events")

    assert note.status_code == 201
    assert note.json()["event_type"] == "note"
    assert update.status_code == 200
    assert [event["event_type"] for event in events.json()] == ["status_changed", "note", "created"]
    assert events.json()[0]["previous_value"] == "open"
    assert events.json()[0]["new_value"] == "investigating"


def test_alert_ingestion_creates_and_deduplicates_linked_incident(client):
    payload = {
        "source": "prometheus",
        "summary": "Monitored application error rate is high",
        "description": "5xx responses exceeded the local threshold.",
        "service_name": "sample-monitored-app",
        "severity": "high",
    }

    created = client.post("/api/v1/alerts", json=payload)
    repeated = client.post("/api/v1/alerts", json=payload)

    assert created.status_code == 201
    assert repeated.status_code == 201
    assert created.json()["deduplicated"] is False
    assert repeated.json()["deduplicated"] is True
    assert repeated.json()["alert"]["id"] == created.json()["alert"]["id"]
    assert repeated.json()["alert"]["occurrence_count"] == 1
    assert repeated.json()["incident"]["id"] == created.json()["incident"]["id"]

    linked_alerts = client.get(f"/api/v1/alerts?incident_id={created.json()['incident']['id']}")
    timeline = client.get(f"/api/v1/incidents/{created.json()['incident']['id']}/events")
    assert len(linked_alerts.json()) == 1
    assert [event["event_type"] for event in timeline.json()] == ["alert_received"]


def test_alertmanager_webhook_normalizes_context_and_resolution(client):
    trace_id = "0123456789abcdef0123456789abcdef"
    payload = {
        "alerts": [
            {
                "status": "firing",
                "labels": {
                    "alertname": "MonitoredAppHighErrorRate",
                    "service": "monitored-app",
                    "severity": "high",
                    "request_id": "request-123",
                    "trace_id": trace_id,
                },
                "annotations": {
                    "summary": "Monitored application error rate is high",
                    "description": "5xx responses exceeded the local threshold.",
                },
                "generatorURL": "http://prometheus:9090/graph?g0.expr=test",
            }
        ]
    }

    firing = client.post("/api/v1/alerts/alertmanager", json=payload)
    assert firing.status_code == 200
    body = firing.json()["items"][0]
    assert body["deduplicated"] is False
    assert body["alert"]["service_name"] == "monitored-app"
    assert body["alert"]["request_id"] == "request-123"
    assert body["alert"]["trace_id"] == trace_id
    assert body["alert"]["status"] == "active"

    payload["alerts"][0]["status"] = "resolved"
    resolved = client.post("/api/v1/alerts/alertmanager", json=payload)
    assert resolved.status_code == 200
    resolved_body = resolved.json()["items"][0]
    assert resolved_body["deduplicated"] is False
    assert resolved_body["alert"]["status"] == "resolved"


def test_alertmanager_warning_is_normalized_and_resolved_first_is_ignored(client):
    warning = client.post(
        "/api/v1/alerts/alertmanager",
        json={"alerts": [{"status": "firing", "labels": {"alertname": "Disk pressure", "severity": "warning"}}]},
    )
    resolved_first = client.post(
        "/api/v1/alerts/alertmanager",
        json={"alerts": [{"status": "resolved", "labels": {"alertname": "Already cleared", "severity": "warning"}}]},
    )

    assert warning.status_code == 200
    assert warning.json()["items"][0]["alert"]["severity"] == "medium"
    assert resolved_first.status_code == 200
    assert resolved_first.json() == {"items": [], "skipped_resolved": 1}


def test_alertmanager_rejects_an_empty_batch(client):
    response = client.post("/api/v1/alerts/alertmanager", json={"alerts": []})
    assert response.status_code == 422


def test_paginated_alert_workspace_filters_service_and_search(client):
    client.post(
        "/api/v1/alerts",
        json={"source": "prometheus", "summary": "Checkout error rate", "service_name": "checkout", "severity": "high"},
    )
    client.post(
        "/api/v1/alerts",
        json={"source": "manual", "summary": "Database signal", "service_name": "database", "severity": "medium"},
    )

    response = client.get("/api/v1/alerts/page", params={"service_name": "check", "search": "error"})

    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["service_name"] == "checkout"


def test_incident_evidence_aggregates_alert_and_timeline_context(client):
    alert_trace_id = "0123456789abcdef0123456789abcdef"
    note_trace_id = "abcdef0123456789abcdef0123456789"
    created = client.post(
        "/api/v1/alerts",
        json={
            "source": "prometheus",
            "summary": "Database errors detected",
            "service_name": "sample-monitored-app",
            "severity": "high",
            "request_id": "alert-request",
            "trace_id": alert_trace_id,
            "evidence_url": "http://prometheus:9090/graph?g0.expr=up",
        },
    ).json()
    incident_id = created["incident"]["id"]
    note = client.post(
        f"/api/v1/incidents/{incident_id}/events",
        json={
            "message": "Correlated a second request in logs.",
            "request_id": "note-request",
            "trace_id": note_trace_id,
        },
    )
    assert note.status_code == 201

    response = client.get(f"/api/v1/incidents/{incident_id}/evidence")

    assert response.status_code == 200
    evidence = response.json()
    assert evidence["incident_id"] == incident_id
    assert evidence["service_name"] == "sample-monitored-app"
    assert evidence["request_ids"] == ["alert-request", "note-request"]
    assert evidence["trace_ids"] == [alert_trace_id, note_trace_id]
    assert evidence["alerts"][0]["id"] == created["alert"]["id"]
    assert evidence["links"]["service_dashboard_url"].endswith("/d/aiops-services/aiops-service-overview")
    assert "service_name" in evidence["links"]["loki_url"]
    assert evidence["links"]["metrics_url"] == "http://localhost:9090/graph?g0.expr=up"
    assert [trace["trace_id"] for trace in evidence["links"]["traces"]] == [alert_trace_id, note_trace_id]


def test_incident_report_is_persisted_as_an_immutable_evidence_snapshot(client):
    incident = create(client, title="Reportable database failure", status="investigating").json()
    client.post(
        f"/api/v1/incidents/{incident['id']}/events",
        json={
            "message": "Matched database timeout to a trace.",
            "request_id": "report-request-1",
            "trace_id": "0123456789abcdef0123456789abcdef",
        },
    )
    investigation = client.post(f"/api/v1/incidents/{incident['id']}/investigations")
    assert investigation.status_code == 201
    client.post(
        f"/api/v1/incidents/{incident['id']}/resolve",
        json={"resolved_by": "Local on-call", "resolution_note": "Restarted the dependency and verified health."},
    )

    created = client.post(f"/api/v1/reports/incidents/{incident['id']}")

    assert created.status_code == 201
    report = created.json()
    assert report["incident_id"] == incident["id"]
    assert report["snapshot"]["incident"]["status"] == "resolved"
    assert report["snapshot"]["incident"]["resolution_note"].startswith("Restarted")
    assert any(event["event_type"] == "resolved" for event in report["snapshot"]["timeline"])
    assert "# Incident Report: Reportable database failure" in report["markdown"]
    assert "report-request-1" in report["markdown"]
    assert report["snapshot"]["investigations"][0]["id"] == investigation.json()["id"]
    assert "## Investigations" in report["markdown"]

    page = client.get("/api/v1/reports", params={"incident_id": incident["id"]})
    fetched = client.get(f"/api/v1/reports/{report['id']}")
    markdown = client.get(f"/api/v1/reports/{report['id']}/export")
    snapshot = client.get(f"/api/v1/reports/{report['id']}/export", params={"format": "json"})

    assert page.status_code == 200
    assert page.json()["total"] == 1
    assert page.json()["items"][0]["id"] == report["id"]
    assert fetched.json()["snapshot"] == report["snapshot"]
    assert markdown.headers["content-type"].startswith("text/markdown")
    assert "attachment; filename=" in markdown.headers["content-disposition"]
    assert snapshot.json()["incident"]["id"] == incident["id"]


def test_incident_report_returns_not_found_for_missing_resources(client):
    assert client.post("/api/v1/reports/incidents/9999").status_code == 404
    assert client.get("/api/v1/reports/9999").status_code == 404


def test_local_investigation_persists_evidence_and_runbook_matches(client):
    incident = create(client, title="Database connection timeout", description="Database health check failed.").json()

    created = client.post(f"/api/v1/incidents/{incident['id']}/investigations")
    listed = client.get(f"/api/v1/incidents/{incident['id']}/investigations")

    assert created.status_code == 201
    body = created.json()
    assert body["mode"] == "deterministic_retrieval"
    assert any(source["path"] == "knowledge-base/database-connectivity.md" for source in body["sources"])
    assert listed.status_code == 200
    assert listed.json()[0]["id"] == body["id"]


def test_local_investigation_retrieves_error_rate_and_availability_runbooks(client):
    error_incident = create(
        client,
        title="Sustained HTTP 5xx error rate",
        description="The sample service is returning 500 responses.",
    ).json()
    unavailable_incident = create(
        client,
        title="Sample service unavailable",
        description="Health check failed and the Prometheus target is down.",
    ).json()

    error_investigation = client.post(f"/api/v1/incidents/{error_incident['id']}/investigations")
    unavailable_investigation = client.post(f"/api/v1/incidents/{unavailable_incident['id']}/investigations")

    assert error_investigation.status_code == 201
    assert unavailable_investigation.status_code == 201
    assert any(source["path"] == "knowledge-base/high-error-rate.md" for source in error_investigation.json()["sources"])
    assert any(source["path"] == "knowledge-base/service-unavailable.md" for source in unavailable_investigation.json()["sources"])


def test_local_investigation_does_not_match_unrelated_runbooks(client):
    incident = create(client, title="Typo on a pricing page", description="Customer reports a spelling issue.").json()
    investigation = client.post(f"/api/v1/incidents/{incident['id']}/investigations")

    assert investigation.status_code == 201
    assert investigation.json()["sources"] == []


def test_ai_analysis_requires_explicit_local_openai_configuration(client, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    incident = create(client, title="Database connection timeout").json()
    investigation = client.post(f"/api/v1/incidents/{incident['id']}/investigations").json()

    response = client.post(f"/api/v1/incidents/{incident['id']}/investigations/{investigation['id']}/ai-analysis")

    assert response.status_code == 503
    assert response.json()["detail"] == "OpenAI is not configured locally"
