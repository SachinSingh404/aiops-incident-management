"""Transport schemas for the initial incident API."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

IncidentStatus = Literal["open", "investigating", "resolved", "closed"]
ActiveIncidentStatus = Literal["open", "investigating"]
IncidentSeverity = Literal["low", "medium", "high", "critical"]


class IncidentCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=10_000)
    source: str = Field(min_length=1, max_length=100)
    severity: IncidentSeverity = "medium"


class IncidentUpdate(BaseModel):
    """Fields that can be changed while manually triaging an incident."""

    model_config = ConfigDict(str_strip_whitespace=True)

    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=10_000)
    # Terminal lifecycle changes require the dedicated resolve, close, and
    # reopen commands so their required audit fields cannot be bypassed.
    status: ActiveIncidentStatus | None = None
    severity: IncidentSeverity | None = None
    source: str | None = Field(default=None, min_length=1, max_length=100)

    @model_validator(mode="after")
    def requires_change(self) -> "IncidentUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one incident field must be provided")
        return self


class IncidentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    description: str | None
    status: IncidentStatus
    severity: IncidentSeverity
    source: str
    assignee: str | None
    acknowledged_at: datetime | None
    resolved_at: datetime | None
    resolved_by: str | None
    resolution_note: str | None
    created_at: datetime
    updated_at: datetime


class IncidentDashboardResponse(BaseModel):
    active_count: int
    acknowledged_active_count: int
    unacknowledged_active_count: int
    critical_count: int
    resolved_count: int
    active_incidents: list[IncidentResponse]
    recent_incidents: list[IncidentResponse]


class IncidentPageResponse(BaseModel):
    items: list[IncidentResponse]
    total: int
    page: int
    page_size: int


class IncidentEventCreate(BaseModel):
    """A manual note with optional identifiers for external observability evidence."""

    model_config = ConfigDict(str_strip_whitespace=True)

    message: str = Field(min_length=1, max_length=10_000)
    request_id: str | None = Field(default=None, max_length=128)
    trace_id: str | None = Field(default=None, min_length=32, max_length=32, pattern=r"^[0-9a-fA-F]{32}$")


class IncidentAcknowledge(BaseModel):
    """Assign and acknowledge an active incident."""

    model_config = ConfigDict(str_strip_whitespace=True)

    assignee: str = Field(min_length=1, max_length=100)


class IncidentResolve(BaseModel):
    """Required operator evidence for an incident resolution."""

    model_config = ConfigDict(str_strip_whitespace=True)

    resolved_by: str = Field(min_length=1, max_length=100)
    resolution_note: str = Field(min_length=1, max_length=10_000)


class IncidentReopen(BaseModel):
    """A terminal incident may only be reopened with a recorded reason."""

    model_config = ConfigDict(str_strip_whitespace=True)

    reason: str = Field(min_length=1, max_length=10_000)


class IncidentClose(BaseModel):
    """Close a resolved incident after the resolution has been verified."""

    model_config = ConfigDict(str_strip_whitespace=True)

    closed_by: str = Field(min_length=1, max_length=100)
    note: str = Field(min_length=1, max_length=10_000)


class IncidentEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    incident_id: int
    event_type: str
    message: str | None
    previous_value: str | None
    new_value: str | None
    request_id: str | None
    trace_id: str | None
    created_at: datetime


class IncidentEvidenceAlert(BaseModel):
    """Alert fields relevant while investigating one incident."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    source: str
    summary: str
    service_name: str
    severity: IncidentSeverity
    status: Literal["active", "resolved"]
    occurrence_count: int
    request_id: str | None
    trace_id: str | None
    evidence_url: str | None
    first_received_at: datetime
    last_received_at: datetime


class IncidentTraceEvidence(BaseModel):
    trace_id: str
    tempo_url: str


class IncidentEvidenceLinks(BaseModel):
    service_dashboard_url: str
    loki_url: str | None
    metrics_url: str | None
    traces: list[IncidentTraceEvidence]


class IncidentEvidenceResponse(BaseModel):
    """Structured local observability context for a single incident."""

    incident_id: int
    service_name: str | None
    window_start: datetime
    window_end: datetime
    request_ids: list[str]
    trace_ids: list[str]
    alerts: list[IncidentEvidenceAlert]
    links: IncidentEvidenceLinks
