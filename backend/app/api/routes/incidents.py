"""Persistence-backed incident APIs and local investigation evidence."""

import json
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode, urlsplit, urlunsplit

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.session import get_db
from app.modules.alerts.models import Alert
from app.modules.incidents.models import Incident, IncidentEvent
from app.modules.incidents.schemas import (
    IncidentCreate,
    IncidentAcknowledge,
    IncidentClose,
    IncidentDashboardResponse,
    IncidentEvidenceAlert,
    IncidentEvidenceLinks,
    IncidentEvidenceResponse,
    IncidentTraceEvidence,
    IncidentEventCreate,
    IncidentEventResponse,
    IncidentPageResponse,
    IncidentResponse,
    IncidentReopen,
    IncidentResolve,
    IncidentSeverity,
    IncidentStatus,
    IncidentUpdate,
)

router = APIRouter(prefix="/incidents", tags=["incidents"])
_TERMINAL_STATUSES = ("resolved", "closed")
_ALLOWED_STATUS_TRANSITIONS: dict[str, set[str]] = {
    "open": {"investigating"},
    "investigating": {"open"},
    "resolved": set(),
    "closed": set(),
}


@router.post("", response_model=IncidentResponse, status_code=status.HTTP_201_CREATED)
def create_incident(
    payload: IncidentCreate,
    db: Annotated[Session, Depends(get_db)],
) -> Incident:
    incident = Incident(**payload.model_dump(), status="open")
    db.add(incident)
    db.flush()
    db.add(
        IncidentEvent(
            incident_id=incident.id,
            event_type="created",
            message="Incident created manually",
            new_value=incident.status,
        )
    )
    db.commit()
    db.refresh(incident)
    return incident


@router.get("", response_model=list[IncidentResponse])
def list_incidents(
    db: Annotated[Session, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    status_filter: Annotated[IncidentStatus | None, Query(alias="status")] = None,
    severity: IncidentSeverity | None = None,
) -> list[Incident]:
    statement = select(Incident)
    if status_filter is not None:
        statement = statement.where(Incident.status == status_filter)
    if severity is not None:
        statement = statement.where(Incident.severity == severity)
    statement = statement.order_by(Incident.created_at.desc(), Incident.id.desc()).limit(limit)
    return list(db.scalars(statement))


@router.get("/page", response_model=IncidentPageResponse)
def page_incidents(
    db: Annotated[Session, Depends(get_db)],
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    status_filter: Annotated[IncidentStatus | None, Query(alias="status")] = None,
    severity: IncidentSeverity | None = None,
    source: str | None = None,
    assignee: str | None = None,
    acknowledged: bool | None = None,
    search: Annotated[str | None, Query(min_length=1, max_length=255)] = None,
    sort: Literal["created_at", "updated_at"] = "updated_at",
    direction: Literal["asc", "desc"] = "desc",
) -> IncidentPageResponse:
    """Paginated operator workspace view with server-side filtering and search."""
    filters = _incident_filters(status_filter, severity, source, assignee, acknowledged, search)
    order_column = Incident.updated_at if sort == "updated_at" else Incident.created_at
    ordering = order_column.asc() if direction == "asc" else order_column.desc()
    total = db.scalar(select(func.count()).select_from(Incident).where(*filters)) or 0
    items = list(
        db.scalars(
            select(Incident)
            .where(*filters)
            .order_by(ordering, Incident.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return IncidentPageResponse(items=items, total=total, page=page, page_size=page_size)


def _incident_filters(
    status_filter: IncidentStatus | None,
    severity: IncidentSeverity | None,
    source: str | None,
    assignee: str | None,
    acknowledged: bool | None,
    search: str | None,
) -> list:
    filters = []
    if status_filter is not None:
        filters.append(Incident.status == status_filter)
    if severity is not None:
        filters.append(Incident.severity == severity)
    if source:
        filters.append(Incident.source == source.strip())
    if assignee:
        filters.append(Incident.assignee.ilike(f"%{assignee.strip()}%"))
    if acknowledged is True:
        filters.append(Incident.acknowledged_at.is_not(None))
    if acknowledged is False:
        filters.append(Incident.acknowledged_at.is_(None))
    if search:
        pattern = f"%{search.strip()}%"
        filters.append(or_(Incident.title.ilike(pattern), Incident.description.ilike(pattern)))
    return filters


@router.get("/summary", response_model=IncidentDashboardResponse)
def incident_dashboard_summary(
    db: Annotated[Session, Depends(get_db)],
) -> IncidentDashboardResponse:
    active_filter = ~Incident.status.in_(_TERMINAL_STATUSES)
    active_count = db.scalar(select(func.count()).select_from(Incident).where(active_filter)) or 0
    acknowledged_active_count = db.scalar(
        select(func.count()).select_from(Incident).where(active_filter, Incident.acknowledged_at.is_not(None))
    ) or 0
    critical_count = db.scalar(
        select(func.count())
        .select_from(Incident)
        .where(active_filter, Incident.severity == "critical")
    ) or 0
    resolved_count = db.scalar(
        select(func.count()).select_from(Incident).where(Incident.status == "resolved")
    ) or 0
    active_incidents = list(
        db.scalars(
            select(Incident)
            .where(active_filter)
            .order_by(Incident.created_at.desc(), Incident.id.desc())
            .limit(5)
        )
    )
    recent_incidents = list(
        db.scalars(select(Incident).order_by(Incident.created_at.desc(), Incident.id.desc()).limit(5))
    )
    return IncidentDashboardResponse(
        active_count=active_count,
        acknowledged_active_count=acknowledged_active_count,
        unacknowledged_active_count=active_count - acknowledged_active_count,
        critical_count=critical_count,
        resolved_count=resolved_count,
        active_incidents=active_incidents,
        recent_incidents=recent_incidents,
    )


def _get_incident_or_404(incident_id: int, db: Session) -> Incident:
    incident = db.get(Incident, incident_id)
    if incident is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found")
    return incident


@router.get("/{incident_id}", response_model=IncidentResponse)
def get_incident(
    incident_id: int,
    db: Annotated[Session, Depends(get_db)],
) -> Incident:
    return _get_incident_or_404(incident_id, db)


@router.get("/{incident_id}/events", response_model=list[IncidentEventResponse])
def list_incident_events(
    incident_id: int,
    db: Annotated[Session, Depends(get_db)],
) -> list[IncidentEvent]:
    _get_incident_or_404(incident_id, db)
    return list(
        db.scalars(
            select(IncidentEvent)
            .where(IncidentEvent.incident_id == incident_id)
            .order_by(IncidentEvent.created_at.desc(), IncidentEvent.id.desc())
        )
    )


@router.get("/{incident_id}/evidence", response_model=IncidentEvidenceResponse)
def get_incident_evidence(
    incident_id: int,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> IncidentEvidenceResponse:
    """Return persisted alert/event context and local observability links."""
    incident = _get_incident_or_404(incident_id, db)
    alerts = list(
        db.scalars(
            select(Alert)
            .where(Alert.incident_id == incident_id)
            .order_by(Alert.last_received_at.desc(), Alert.id.desc())
        )
    )
    events = list(
        db.scalars(
            select(IncidentEvent)
            .where(IncidentEvent.incident_id == incident_id)
            .order_by(IncidentEvent.created_at.asc(), IncidentEvent.id.asc())
        )
    )
    request_ids = _unique_values([event.request_id for event in events] + [alert.request_id for alert in alerts])
    trace_ids = _unique_values([event.trace_id for event in events] + [alert.trace_id for alert in alerts])
    service_name = alerts[0].service_name if alerts else None
    settings: Settings = request.app.state.settings

    window_end = max([incident.updated_at, *(alert.last_received_at for alert in alerts)])
    return IncidentEvidenceResponse(
        incident_id=incident.id,
        service_name=service_name,
        window_start=incident.created_at,
        window_end=window_end,
        request_ids=request_ids,
        trace_ids=trace_ids,
        alerts=[IncidentEvidenceAlert.model_validate(alert) for alert in alerts],
        links=IncidentEvidenceLinks(
            service_dashboard_url=settings.grafana_service_dashboard_url,
            loki_url=_grafana_explore_url(
                settings.grafana_explore_url, "loki", _loki_query(service_name), incident.created_at, window_end
            ) if service_name else None,
            metrics_url=_metrics_url(alerts, service_name, settings, incident.created_at, window_end) if service_name else None,
            traces=[
                IncidentTraceEvidence(
                    trace_id=trace_id,
                    tempo_url=_grafana_explore_url(
                        settings.grafana_explore_url, "tempo", f'{{ trace:id = "{trace_id}" }}', incident.created_at, window_end
                    ),
                )
                for trace_id in trace_ids
            ],
        ),
    )


def _unique_values(values: list[str | None]) -> list[str]:
    return list(dict.fromkeys(value for value in values if value))


def _loki_query(service_name: str) -> str:
    escaped = service_name.replace("\\", "\\\\").replace('"', '\\"')
    return f'{{service_name="{escaped}"}}'


def _grafana_explore_url(
    base_url: str, datasource: str, query: str, window_start: datetime, window_end: datetime
) -> str:
    padding = timedelta(minutes=15)
    start_ms = int((window_start - padding).timestamp() * 1000)
    end_ms = int((window_end + padding).timestamp() * 1000)
    panes = {
        "incident": {
            "datasource": datasource,
            "queries": [{"refId": "A", "expr": query, "query": query}],
            "range": {"from": str(start_ms), "to": str(end_ms)},
        }
    }
    return f"{base_url}?{urlencode({'schemaVersion': '1', 'panes': json.dumps(panes, separators=(',', ':'))})}"


def _metrics_url(
    alerts: list[Alert], service_name: str, settings: Settings, window_start: datetime, window_end: datetime
) -> str:
    evidence_url = next((alert.evidence_url for alert in alerts if alert.evidence_url), None)
    if evidence_url:
        parts = urlsplit(evidence_url)
        public = urlsplit(settings.prometheus_url)
        return urlunsplit((public.scheme, public.netloc, parts.path, parts.query, parts.fragment))
    query = f'sum by (service) (rate(aiops_http_requests_total{{service="{service_name}"}}[5m]))'
    return _grafana_explore_url(settings.grafana_explore_url, "prometheus", query, window_start, window_end)


@router.post("/{incident_id}/events", response_model=IncidentEventResponse, status_code=status.HTTP_201_CREATED)
def create_incident_note(
    incident_id: int,
    payload: IncidentEventCreate,
    db: Annotated[Session, Depends(get_db)],
) -> IncidentEvent:
    incident = _get_incident_or_404(incident_id, db)
    event = IncidentEvent(incident_id=incident_id, event_type="note", **payload.model_dump())
    db.add(event)
    incident.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(event)
    return event


@router.post("/{incident_id}/acknowledge", response_model=IncidentResponse)
def acknowledge_incident(
    incident_id: int,
    payload: IncidentAcknowledge,
    db: Annotated[Session, Depends(get_db)],
) -> Incident:
    """Record the operator currently responsible for an active incident."""
    incident = _get_incident_or_404(incident_id, db)
    if incident.status in _TERMINAL_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Resolved or closed incidents cannot be acknowledged",
        )

    previous_assignee = incident.assignee
    incident.assignee = payload.assignee
    if incident.acknowledged_at is None:
        incident.acknowledged_at = datetime.now(timezone.utc)
    message = (
        f"Incident acknowledged by {payload.assignee}"
        if previous_assignee is None
        else f"Incident ownership reassigned from {previous_assignee} to {payload.assignee}"
    )
    db.add(
        IncidentEvent(
            incident_id=incident.id,
            event_type="acknowledged",
            message=message,
            previous_value=previous_assignee,
            new_value=payload.assignee,
        )
    )
    db.commit()
    db.refresh(incident)
    return incident


@router.post("/{incident_id}/resolve", response_model=IncidentResponse)
def resolve_incident(
    incident_id: int,
    payload: IncidentResolve,
    db: Annotated[Session, Depends(get_db)],
) -> Incident:
    """Resolve an active incident while retaining the operator's conclusion."""
    incident = _get_incident_or_404(incident_id, db)
    if incident.status in _TERMINAL_STATUSES:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Incident is already terminal")

    previous_status = incident.status
    incident.status = "resolved"
    incident.resolved_at = datetime.now(timezone.utc)
    incident.resolved_by = payload.resolved_by
    incident.resolution_note = payload.resolution_note
    db.add(
        IncidentEvent(
            incident_id=incident.id,
            event_type="resolved",
            message=payload.resolution_note,
            previous_value=previous_status,
            new_value="resolved",
        )
    )
    db.commit()
    db.refresh(incident)
    return incident


@router.post("/{incident_id}/reopen", response_model=IncidentResponse)
def reopen_incident(
    incident_id: int,
    payload: IncidentReopen,
    db: Annotated[Session, Depends(get_db)],
) -> Incident:
    """Reopen a terminal incident and retain its reopening reason in the timeline."""
    incident = _get_incident_or_404(incident_id, db)
    if incident.status not in _TERMINAL_STATUSES:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Only terminal incidents can be reopened")

    previous_status = incident.status
    incident.status = "open"
    incident.resolved_at = None
    incident.resolved_by = None
    incident.resolution_note = None
    db.add(
        IncidentEvent(
            incident_id=incident.id,
            event_type="reopened",
            message=payload.reason,
            previous_value=previous_status,
            new_value="open",
        )
    )
    db.commit()
    db.refresh(incident)
    return incident


@router.post("/{incident_id}/close", response_model=IncidentResponse)
def close_incident(
    incident_id: int,
    payload: IncidentClose,
    db: Annotated[Session, Depends(get_db)],
) -> Incident:
    """Close a resolved incident while preserving its verified resolution."""
    incident = _get_incident_or_404(incident_id, db)
    if incident.status != "resolved":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Only resolved incidents can be closed")
    incident.status = "closed"
    db.add(
        IncidentEvent(
            incident_id=incident.id,
            event_type="closed",
            message=f"Closed by {payload.closed_by}: {payload.note}",
            previous_value="resolved",
            new_value="closed",
        )
    )
    db.commit()
    db.refresh(incident)
    return incident


@router.patch("/{incident_id}", response_model=IncidentResponse)
def update_incident(
    incident_id: int,
    payload: IncidentUpdate,
    db: Annotated[Session, Depends(get_db)],
) -> Incident:
    incident = _get_incident_or_404(incident_id, db)

    changes = payload.model_dump(exclude_unset=True)
    requested_status = changes.get("status")
    if requested_status is not None and requested_status != incident.status:
        if requested_status not in _ALLOWED_STATUS_TRANSITIONS[incident.status]:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot change incident status from '{incident.status}' to '{requested_status}'",
            )

    for field, value in changes.items():
        previous_value = getattr(incident, field)
        setattr(incident, field, value)
        if previous_value != value:
            db.add(
                IncidentEvent(
                    incident_id=incident.id,
                    event_type=f"{field}_changed" if field in {"status", "severity"} else "field_changed",
                    message=f"{field.replace('_', ' ').capitalize()} changed manually",
                    previous_value=previous_value,
                    new_value=value,
                )
            )
    db.commit()
    db.refresh(incident)
    return incident
