"""Transport schemas for normalized monitoring alerts."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl

from app.modules.incidents.schemas import IncidentResponse, IncidentSeverity

AlertStatus = Literal["active", "resolved"]


class AlertmanagerAlert(BaseModel):
    """The Alertmanager fields used by the local webhook adapter."""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    status: Literal["firing", "resolved"]
    labels: dict[str, str] = Field(default_factory=dict)
    annotations: dict[str, str] = Field(default_factory=dict)
    generatorURL: str | None = Field(default=None, max_length=2_048)
    fingerprint: str | None = Field(default=None, max_length=255)
    startsAt: datetime | None = None


class AlertmanagerWebhook(BaseModel):
    """Alertmanager webhook batches must contain at least one alert."""

    model_config = ConfigDict(extra="ignore")

    alerts: list[AlertmanagerAlert] = Field(min_length=1, max_length=100)


class AlertIngest(BaseModel):
    """Local alert contract; adapters may map provider payloads into this form."""

    model_config = ConfigDict(str_strip_whitespace=True)

    source: str = Field(min_length=1, max_length=100)
    summary: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=10_000)
    service_name: str = Field(min_length=1, max_length=100)
    severity: IncidentSeverity = "medium"
    status: AlertStatus = "active"
    request_id: str | None = Field(default=None, max_length=128)
    trace_id: str | None = Field(default=None, min_length=32, max_length=32, pattern=r"^[0-9a-fA-F]{32}$")
    evidence_url: HttpUrl | None = None
    deduplication_key: str | None = Field(default=None, max_length=2_048)


class AlertResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    fingerprint: str
    source: str
    summary: str
    description: str | None
    service_name: str
    severity: IncidentSeverity
    status: AlertStatus
    occurrence_count: int
    incident_id: int
    request_id: str | None
    trace_id: str | None
    evidence_url: str | None
    first_received_at: datetime
    last_received_at: datetime
    created_at: datetime
    updated_at: datetime


class AlertIngestResponse(BaseModel):
    alert: AlertResponse
    incident: IncidentResponse
    deduplicated: bool


class AlertmanagerWebhookResponse(BaseModel):
    items: list[AlertIngestResponse]
    skipped_resolved: int = 0


class AlertPageResponse(BaseModel):
    items: list[AlertResponse]
    total: int
    page: int
    page_size: int
