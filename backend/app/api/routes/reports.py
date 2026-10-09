"""Deterministic, persisted incident-report generation and export."""

import json
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.modules.alerts.models import Alert
from app.modules.incidents.models import Incident, IncidentEvent
from app.modules.investigations.models import Investigation
from app.modules.reports.models import IncidentReport
from app.modules.reports.schemas import IncidentReportDetail, IncidentReportPage, IncidentReportResponse

router = APIRouter(prefix="/reports", tags=["reports"])


def _incident_or_404(incident_id: int, db: Session) -> Incident:
    incident = db.get(Incident, incident_id)
    if incident is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found")
    return incident


def _report_or_404(report_id: int, db: Session) -> IncidentReport:
    report = db.get(IncidentReport, report_id)
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    return report


@router.post("/incidents/{incident_id}", response_model=IncidentReportDetail, status_code=status.HTTP_201_CREATED)
def generate_incident_report(
    incident_id: int,
    db: Annotated[Session, Depends(get_db)],
) -> IncidentReport:
    """Create an immutable point-in-time report from persisted incident evidence."""
    incident = _incident_or_404(incident_id, db)
    alerts = list(db.scalars(select(Alert).where(Alert.incident_id == incident_id).order_by(Alert.id.asc())))
    events = list(
        db.scalars(
            select(IncidentEvent)
            .where(IncidentEvent.incident_id == incident_id)
            .order_by(IncidentEvent.created_at.asc(), IncidentEvent.id.asc())
        )
    )
    investigations = list(
        db.scalars(
            select(Investigation)
            .where(Investigation.incident_id == incident_id)
            .order_by(Investigation.created_at.asc(), Investigation.id.asc())
        )
    )
    snapshot = _snapshot(incident, alerts, events, investigations)
    report = IncidentReport(
        incident_id=incident.id,
        title=f"Incident #{incident.id}: {incident.title}",
        summary=_summary(incident, alerts),
        markdown=_markdown(snapshot),
        snapshot=snapshot,
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return report


@router.get("", response_model=IncidentReportPage)
def list_reports(
    db: Annotated[Session, Depends(get_db)],
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    incident_id: int | None = None,
) -> IncidentReportPage:
    filters = [IncidentReport.incident_id == incident_id] if incident_id is not None else []
    total = db.scalar(select(func.count()).select_from(IncidentReport).where(*filters)) or 0
    reports = list(
        db.scalars(
            select(IncidentReport)
            .where(*filters)
            .order_by(IncidentReport.created_at.desc(), IncidentReport.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return IncidentReportPage(items=reports, total=total, page=page, page_size=page_size)


@router.get("/{report_id}", response_model=IncidentReportDetail)
def get_report(report_id: int, db: Annotated[Session, Depends(get_db)]) -> IncidentReport:
    return _report_or_404(report_id, db)


@router.get("/{report_id}/export")
def export_report(
    report_id: int,
    db: Annotated[Session, Depends(get_db)],
    format: Literal["markdown", "json"] = "markdown",
) -> Response:
    report = _report_or_404(report_id, db)
    filename = f"incident-report-{report.incident_id}-{report.id}"
    if format == "json":
        return Response(
            content=json.dumps(report.snapshot, indent=2, ensure_ascii=False),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="{filename}.json"'},
        )
    return Response(
        content=report.markdown,
        media_type="text/markdown",
        headers={"Content-Disposition": f'attachment; filename="{filename}.md"'},
    )


def _summary(incident: Incident, alerts: list[Alert]) -> str:
    return (
        f"{incident.status.capitalize()} {incident.severity} incident"
        f" with {len(alerts)} linked monitoring alert{'s' if len(alerts) != 1 else ''}."
    )


def _snapshot(
    incident: Incident,
    alerts: list[Alert],
    events: list[IncidentEvent],
    investigations: list[Investigation],
) -> dict:
    return {
        "generated_from": "persisted_local_evidence",
        "incident": {
            "id": incident.id,
            "title": incident.title,
            "description": incident.description,
            "status": incident.status,
            "severity": incident.severity,
            "source": incident.source,
            "assignee": incident.assignee,
            "acknowledged_at": _iso(incident.acknowledged_at),
            "resolved_at": _iso(incident.resolved_at),
            "resolved_by": incident.resolved_by,
            "resolution_note": incident.resolution_note,
            "created_at": _iso(incident.created_at),
            "updated_at": _iso(incident.updated_at),
        },
        "alerts": [
            {
                "id": alert.id,
                "source": alert.source,
                "summary": alert.summary,
                "description": alert.description,
                "service_name": alert.service_name,
                "severity": alert.severity,
                "status": alert.status,
                "occurrence_count": alert.occurrence_count,
                "request_id": alert.request_id,
                "trace_id": alert.trace_id,
                "evidence_url": alert.evidence_url,
                "first_received_at": _iso(alert.first_received_at),
                "last_received_at": _iso(alert.last_received_at),
            }
            for alert in alerts
        ],
        "timeline": [
            {
                "event_type": event.event_type,
                "message": event.message,
                "previous_value": event.previous_value,
                "new_value": event.new_value,
                "request_id": event.request_id,
                "trace_id": event.trace_id,
                "created_at": _iso(event.created_at),
            }
            for event in events
        ],
        "investigations": [
            {
                "id": investigation.id,
                "mode": investigation.mode,
                "summary": investigation.summary,
                "findings": investigation.findings,
                "sources": investigation.sources,
                "ai_status": investigation.ai_status,
                "ai_analysis": investigation.ai_analysis,
                "created_at": _iso(investigation.created_at),
            }
            for investigation in investigations
        ],
    }


def _markdown(snapshot: dict) -> str:
    incident = snapshot["incident"]
    lines = [
        f"# Incident Report: {incident['title']}",
        "",
        "## Incident summary",
        f"- Incident ID: {incident['id']}",
        f"- Status: {incident['status']}",
        f"- Severity: {incident['severity']}",
        f"- Source: {incident['source']}",
        f"- Owner: {incident['assignee'] or 'Unassigned'}",
        f"- Created: {incident['created_at']}",
        f"- Last updated: {incident['updated_at']}",
        "",
        "## Description",
        incident["description"] or "No description was provided.",
        "",
        "## Resolution",
        f"- Resolved at: {incident['resolved_at'] or 'Not resolved'}",
        f"- Resolved by: {incident['resolved_by'] or 'Not resolved'}",
        incident["resolution_note"] or "No resolution note has been recorded.",
        "",
        "## Linked alerts",
    ]
    if snapshot["alerts"]:
        lines.extend(
            f"- [{alert['status']}] {alert['summary']} ({alert['service_name']}, {alert['occurrence_count']} occurrences)"
            for alert in snapshot["alerts"]
        )
    else:
        lines.append("No linked alerts.")
    lines.extend(["", "## Investigation timeline"])
    if snapshot["timeline"]:
        lines.extend(
            f"- {event['created_at']}: {event['event_type']} — {event['message'] or 'No message'}"
            for event in snapshot["timeline"]
        )
    else:
        lines.append("No timeline entries.")
    lines.extend(["", "## Investigations"])
    if snapshot["investigations"]:
        for investigation in snapshot["investigations"]:
            source_lines = [
                f"- {source['title']} ({source['path']}; relevance {source['score']})"
                for source in investigation["sources"]
            ] or ["- No matched local runbooks."]
            lines.extend([
                f"### Investigation #{investigation['id']} ({investigation['mode']})",
                investigation["summary"],
                "Findings:",
                *[f"- {finding['text']}" for finding in investigation["findings"]],
                "Sources:",
                *source_lines,
            ])
            if investigation["ai_analysis"]:
                lines.extend(["AI advisory analysis:", investigation["ai_analysis"]])
            elif investigation["ai_status"] != "not_requested":
                lines.append(f"AI advisory analysis status: {investigation['ai_status']}")
    else:
        lines.append("No saved investigations.")
    lines.extend(["", "## Evidence identifiers"])
    identifiers = [
        f"- Request ID: {item['request_id']}" for item in [*snapshot["alerts"], *snapshot["timeline"]] if item["request_id"]
    ] + [
        f"- Trace ID: {item['trace_id']}" for item in [*snapshot["alerts"], *snapshot["timeline"]] if item["trace_id"]
    ]
    lines.extend(identifiers or ["No request or trace identifiers were recorded."])
    return "\n".join(lines) + "\n"


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None
