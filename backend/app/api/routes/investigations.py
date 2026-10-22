"""Local, deterministic investigation snapshots with curated runbook retrieval."""

import re
import logging
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from openai import RateLimitError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.modules.alerts.models import Alert
from app.modules.incidents.models import Incident, IncidentEvent
from app.modules.investigations.models import Investigation
from app.modules.investigations.schemas import InvestigationResponse
from app.modules.investigations.openai_provider import AIUnavailableError, synthesize

router = APIRouter(prefix="/incidents/{incident_id}/investigations", tags=["investigations"])
_KNOWLEDGE_BASE = Path(__file__).resolve().parents[4] / "knowledge-base"
logger = logging.getLogger("backend.investigations")
_STOPWORDS = {
    "about", "after", "alert", "alerts", "also", "and", "are", "been", "check", "created", "error",
    "from", "has", "have", "incident", "into", "its", "local", "manually", "more", "note", "not",
    "the", "this", "that", "then", "their", "they", "was", "were", "with", "your",
}


@router.post("", response_model=InvestigationResponse, status_code=status.HTTP_201_CREATED)
def create_investigation(incident_id: int, db: Annotated[Session, Depends(get_db)]) -> Investigation:
    incident = db.get(Incident, incident_id)
    if incident is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found")
    alerts = list(db.scalars(select(Alert).where(Alert.incident_id == incident_id)))
    events = list(db.scalars(select(IncidentEvent).where(IncidentEvent.incident_id == incident_id)))
    sources = _retrieve(incident, alerts, events)
    findings = _findings(incident, alerts, events, sources)
    investigation = Investigation(
        incident_id=incident_id,
        summary=(f"Deterministic investigation collected {len(alerts)} alert(s), {len(events)} timeline event(s), "
                 f"and {len(sources)} matching local runbook source(s)."),
        findings=findings,
        sources=sources,
        context=_context(incident, alerts, events),
    )
    db.add(investigation)
    db.commit()
    db.refresh(investigation)
    return investigation


@router.get("", response_model=list[InvestigationResponse])
def list_investigations(incident_id: int, db: Annotated[Session, Depends(get_db)]) -> list[Investigation]:
    if db.get(Incident, incident_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found")
    return list(db.scalars(select(Investigation).where(Investigation.incident_id == incident_id).order_by(Investigation.created_at.desc(), Investigation.id.desc())))


@router.post("/{investigation_id}/ai-analysis", response_model=InvestigationResponse)
def create_ai_analysis(
    incident_id: int,
    investigation_id: int,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> Investigation:
    investigation = db.get(Investigation, investigation_id)
    if investigation is None or investigation.incident_id != incident_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Investigation not found")
    try:
        investigation.ai_analysis = synthesize(investigation, request.app.state.settings)
        investigation.ai_status = "completed"
    except AIUnavailableError:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="OpenAI is not configured locally") from None
    except RateLimitError:
        investigation.ai_status = "rate_limited"
        db.commit()
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="OpenAI rate limit or project quota was reached") from None
    except Exception as exc:
        investigation.ai_status = "failed"
        db.commit()
        logger.warning(
            "openai_analysis_failed error_type=%s provider_status=%s",
            type(exc).__name__,
            getattr(exc, "status_code", None),
        )
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="OpenAI analysis could not be completed") from None
    db.commit()
    db.refresh(investigation)
    return investigation


def _retrieve(incident: Incident, alerts: list[Alert], events: list[IncidentEvent]) -> list[dict]:
    # Do not use generic, automatically-generated event messages for retrieval:
    # they make every runbook look relevant merely because it contains "incident".
    query = " ".join(
        filter(
            None,
            [incident.title, incident.description, incident.source, *(alert.summary for alert in alerts),
             *(event.message or "" for event in events if event.event_type == "note")],
        )
    ).lower()
    query_words = _terms(query)
    candidates: list[tuple[int, Path, str]] = []
    for path in sorted(_KNOWLEDGE_BASE.glob("**/*.md")):
        text = path.read_text(encoding="utf-8")
        document_words = _terms(text)
        score = len(query_words & document_words)
        if score >= 2:
            candidates.append((score, path, text))
    return [
        {"title": _title(text, path.stem), "path": str(path.relative_to(_KNOWLEDGE_BASE.parent)), "score": score,
         "excerpt": _excerpt(text, query_words)}
        for score, path, text in sorted(candidates, key=lambda item: (-item[0], item[1].name))[:5]
    ]


def _terms(value: str) -> set[str]:
    return {
        word for word in re.findall(r"[a-z0-9]{3,}", value.lower())
        if word not in _STOPWORDS
    }


def _context(incident: Incident, alerts: list[Alert], events: list[IncidentEvent]) -> dict:
    """Saved evidence used for opt-in advisory analysis; never includes credentials."""
    return {
        "incident": {
            "id": incident.id,
            "title": incident.title,
            "description": incident.description,
            "source": incident.source,
            "status": incident.status,
            "severity": incident.severity,
        },
        "alerts": [
            {
                "id": alert.id,
                "summary": alert.summary,
                "description": alert.description,
                "service_name": alert.service_name,
                "severity": alert.severity,
                "status": alert.status,
                "request_id": alert.request_id,
                "trace_id": alert.trace_id,
            }
            for alert in alerts
        ],
        "timeline": [
            {
                "id": event.id,
                "event_type": event.event_type,
                "message": event.message,
                "request_id": event.request_id,
                "trace_id": event.trace_id,
            }
            for event in events[-10:]
        ],
    }


def _findings(incident: Incident, alerts: list[Alert], events: list[IncidentEvent], sources: list[dict]) -> list[dict]:
    findings = [
        {"kind": "incident_state", "text": f"Incident is {incident.status} with {incident.severity} severity."},
        {"kind": "alert_context", "text": f"{len(alerts)} linked monitoring alert(s) are recorded."},
        {"kind": "timeline_context", "text": f"{len(events)} investigation timeline event(s) are recorded."},
    ]
    if sources:
        findings.append({"kind": "runbook_match", "text": f"{len(sources)} local runbook source(s) matched the incident evidence."})
    else:
        findings.append({"kind": "runbook_match", "text": "No local runbook source matched the incident evidence."})
    return findings


def _title(text: str, fallback: str) -> str:
    for line in text.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return fallback.replace("-", " ").title()


def _excerpt(text: str, query_words: set[str]) -> str:
    for line in text.splitlines():
        if query_words & set(re.findall(r"[a-z0-9]{3,}", line.lower())):
            return line.strip()[:300]
    return text.strip()[:300]
