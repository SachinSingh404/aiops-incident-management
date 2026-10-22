"""Normalized alert ingestion and read-only alert views."""

from datetime import datetime, timezone
from hashlib import sha256
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.modules.alerts.models import Alert
from app.modules.alerts.schemas import (
    AlertIngest,
    AlertIngestResponse,
    AlertResponse,
    AlertStatus,
    AlertPageResponse,
    AlertmanagerAlert,
    AlertmanagerWebhook,
    AlertmanagerWebhookResponse,
)
from app.modules.incidents.models import Incident, IncidentEvent
from app.modules.incidents.schemas import IncidentResponse

router = APIRouter(prefix="/alerts", tags=["alerts"])
_SEVERITY_RANK = {"low": 1, "medium": 2, "high": 3, "critical": 4}
_TERMINAL_INCIDENT_STATUSES = {"resolved", "closed"}


def _fingerprint(payload: AlertIngest) -> str:
    stable_identity = "\x1f".join(
        (payload.source.lower(), payload.service_name.lower(), payload.deduplication_key or payload.summary.lower())
    )
    return sha256(stable_identity.encode("utf-8")).hexdigest()


def _get_alert_or_404(alert_id: int, db: Session) -> Alert:
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found")
    return alert


def _get_incident_or_404(incident_id: int, db: Session) -> Incident:
    incident = db.get(Incident, incident_id)
    if incident is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Linked incident not found")
    return incident


def _ingest(payload: AlertIngest, db: Session) -> AlertIngestResponse:
    """Persist one normalized alert; shared by the public local webhook adapter."""
    fingerprint = _fingerprint(payload)
    alert = db.scalar(select(Alert).where(Alert.fingerprint == fingerprint))
    now = datetime.now(timezone.utc)
    # This flag describes whether the incoming delivery was an exact duplicate,
    # not merely whether it belongs to an existing alert record.
    deduplicated = False
    if alert is None:
        incident = Incident(
            title=payload.summary,
            description=payload.description,
            source=payload.source,
            severity=payload.severity,
        )
        db.add(incident)
        db.flush()
        alert = Alert(
            fingerprint=fingerprint,
            source=payload.source,
            summary=payload.summary,
            description=payload.description,
            service_name=payload.service_name,
            severity=payload.severity,
            status=payload.status,
            incident_id=incident.id,
            request_id=payload.request_id,
            trace_id=payload.trace_id,
            evidence_url=str(payload.evidence_url) if payload.evidence_url else None,
            last_received_at=now,
        )
        db.add(alert)
        db.add(
            IncidentEvent(
                incident_id=incident.id,
                event_type="alert_received",
                message=f"New {payload.source} alert received for {payload.service_name}",
                new_value=payload.severity,
                request_id=payload.request_id,
                trace_id=payload.trace_id,
            )
        )
    else:
        incident = _get_incident_or_404(alert.incident_id, db)
        is_repeat_delivery = (
            alert.status == payload.status
            and alert.severity == payload.severity
            and alert.description == payload.description
            and alert.request_id == payload.request_id
            and alert.trace_id == payload.trace_id
            and alert.evidence_url == (str(payload.evidence_url) if payload.evidence_url else None)
        )
        if is_repeat_delivery:
            return AlertIngestResponse(alert=alert, incident=incident, deduplicated=True)
        alert.description = payload.description
        alert.severity = payload.severity
        alert.status = payload.status
        alert.request_id = payload.request_id
        alert.trace_id = payload.trace_id
        alert.evidence_url = str(payload.evidence_url) if payload.evidence_url else None
        alert.occurrence_count += 1
        alert.last_received_at = now

        if payload.status == "active":
            if incident.status in _TERMINAL_INCIDENT_STATUSES:
                previous_status = incident.status
                incident.status = "open"
                incident.resolved_at = None
                incident.resolved_by = None
                incident.resolution_note = None
                db.add(
                    IncidentEvent(
                        incident_id=incident.id,
                        event_type="reopened_from_alert",
                        message="Incident reopened by a recurring alert",
                        previous_value=previous_status,
                        new_value="open",
                        request_id=payload.request_id,
                        trace_id=payload.trace_id,
                    )
                )
            if _SEVERITY_RANK[payload.severity] > _SEVERITY_RANK[incident.severity]:
                previous_severity = incident.severity
                incident.severity = payload.severity
                db.add(
                    IncidentEvent(
                        incident_id=incident.id,
                        event_type="severity_changed",
                        message="Severity raised by a recurring alert",
                        previous_value=previous_severity,
                        new_value=payload.severity,
                        request_id=payload.request_id,
                        trace_id=payload.trace_id,
                    )
                )
            event_type = "alert_received"
            message = f"Recurring {payload.source} alert received for {payload.service_name}"
        else:
            event_type = "alert_resolved"
            message = f"{payload.source.capitalize()} alert marked resolved"
        incident.updated_at = now
        db.add(
            IncidentEvent(
                incident_id=incident.id,
                event_type=event_type,
                message=message,
                request_id=payload.request_id,
                trace_id=payload.trace_id,
            )
        )

    # Allocate server-generated IDs/defaults before validating the response;
    # the caller still owns the surrounding transaction and commit.
    db.flush()
    return AlertIngestResponse(alert=alert, incident=incident, deduplicated=deduplicated)


@router.post("", response_model=AlertIngestResponse, status_code=status.HTTP_201_CREATED)
def ingest_alert(payload: AlertIngest, db: Annotated[Session, Depends(get_db)]) -> AlertIngestResponse:
    result = _ingest(payload, db)
    db.commit()
    return result


@router.post("/alertmanager", response_model=AlertmanagerWebhookResponse)
def ingest_alertmanager_webhook(
    payload: AlertmanagerWebhook,
    db: Annotated[Session, Depends(get_db)],
) -> AlertmanagerWebhookResponse:
    """Normalize an Alertmanager delivery atomically and ignore resolved-first alerts."""
    mapped = [_alertmanager_alert_to_ingest(item) for item in payload.alerts]
    # A resolved notification can arrive before its firing notification.  Do
    # not create an incident for that case, but do process a resolution for an
    # alert that we already persist.
    processable: list[AlertIngest] = []
    skipped_resolved = 0
    for item in mapped:
        exists = db.scalar(select(Alert.id).where(Alert.fingerprint == _fingerprint(item))) is not None
        if item.status == "resolved" and not exists:
            skipped_resolved += 1
            continue
        processable.append(item)
    try:
        results = [_ingest(item, db) for item in processable]
        db.commit()
    except Exception:
        db.rollback()
        raise
    return AlertmanagerWebhookResponse(items=results, skipped_resolved=skipped_resolved)


def _alertmanager_alert_to_ingest(item: AlertmanagerAlert) -> AlertIngest:
    labels = item.labels
    annotations = item.annotations
    trace_id = _context_value("trace_id", labels, annotations)

    summary = (annotations.get("summary") or labels.get("alertname", "Prometheus alert")).strip()[:255]
    description = annotations.get("description")
    identity_labels = {
        key: value for key, value in labels.items() if key not in {"severity", "alertname"}
    }
    identity = item.fingerprint or "|".join(f"{key}={value}" for key, value in sorted(identity_labels.items()))
    # Alertmanager retains a fingerprint across alert episodes.  startsAt
    # distinguishes a later firing from the earlier resolved occurrence.
    if item.startsAt is not None:
        identity = f"{identity}|startsAt={item.startsAt.isoformat()}"
    return AlertIngest(
        source="prometheus",
        summary=summary or "Prometheus alert",
        description=description[:10_000] if description else None,
        service_name=(
            labels.get("service_name")
            or labels.get("service")
            or labels.get("job")
            or labels.get("instance")
            or "unknown-service"
        ),
        severity=_severity(labels.get("severity")),
        status="resolved" if item.status == "resolved" else "active",
        request_id=_context_value("request_id", labels, annotations),
        trace_id=trace_id if _is_trace_id(trace_id) else None,
        evidence_url=item.generatorURL if _is_http_url(item.generatorURL) else None,
        deduplication_key=identity[:2_048] if identity else None,
    )


def _severity(value: str | None) -> str:
    return {
        "info": "low",
        "warning": "medium",
        "error": "high",
        "critical": "critical",
        "page": "critical",
        "low": "low",
        "medium": "medium",
        "high": "high",
    }.get((value or "").lower(), "medium")


def _context_value(name: str, labels: dict[str, str], annotations: dict[str, str]) -> str | None:
    return labels.get(name) or annotations.get(name)


def _is_trace_id(value: str | None) -> bool:
    return value is not None and len(value) == 32 and all(character in "0123456789abcdefABCDEF" for character in value)


def _is_http_url(value: str | None) -> bool:
    return value is not None and (value.startswith("http://") or value.startswith("https://"))


@router.get("", response_model=list[AlertResponse])
def list_alerts(
    db: Annotated[Session, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    status_filter: Annotated[AlertStatus | None, Query(alias="status")] = None,
    incident_id: int | None = None,
) -> list[Alert]:
    statement = select(Alert)
    if status_filter is not None:
        statement = statement.where(Alert.status == status_filter)
    if incident_id is not None:
        statement = statement.where(Alert.incident_id == incident_id)
    return list(db.scalars(statement.order_by(Alert.last_received_at.desc(), Alert.id.desc()).limit(limit)))


@router.get("/page", response_model=AlertPageResponse)
def page_alerts(
    db: Annotated[Session, Depends(get_db)],
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    status_filter: Annotated[AlertStatus | None, Query(alias="status")] = None,
    source: str | None = None,
    service_name: str | None = None,
    search: Annotated[str | None, Query(min_length=1, max_length=255)] = None,
    sort: Literal["last_received_at", "first_received_at"] = "last_received_at",
    direction: Literal["asc", "desc"] = "desc",
) -> AlertPageResponse:
    """Paginated monitoring-alert view for the operator workspace."""
    filters = []
    if status_filter is not None:
        filters.append(Alert.status == status_filter)
    if source:
        filters.append(Alert.source == source.strip())
    if service_name:
        filters.append(Alert.service_name.ilike(f"%{service_name.strip()}%"))
    if search:
        pattern = f"%{search.strip()}%"
        filters.append(or_(Alert.summary.ilike(pattern), Alert.description.ilike(pattern)))
    order_column = Alert.last_received_at if sort == "last_received_at" else Alert.first_received_at
    ordering = order_column.asc() if direction == "asc" else order_column.desc()
    total = db.scalar(select(func.count()).select_from(Alert).where(*filters)) or 0
    items = list(
        db.scalars(
            select(Alert)
            .where(*filters)
            .order_by(ordering, Alert.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return AlertPageResponse(items=items, total=total, page=page, page_size=page_size)


@router.get("/{alert_id}", response_model=AlertResponse)
def get_alert(alert_id: int, db: Annotated[Session, Depends(get_db)]) -> Alert:
    return _get_alert_or_404(alert_id, db)
