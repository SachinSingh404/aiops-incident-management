"""Transport schemas for deterministic incident reports."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class IncidentReportResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    incident_id: int
    title: str
    summary: str
    created_at: datetime


class IncidentReportDetail(IncidentReportResponse):
    markdown: str
    snapshot: dict[str, Any]


class IncidentReportPage(BaseModel):
    items: list[IncidentReportResponse]
    total: int
    page: int
    page_size: int
