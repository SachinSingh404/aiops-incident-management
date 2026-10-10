from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class InvestigationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    incident_id: int
    mode: str
    summary: str
    findings: list[dict[str, Any]]
    sources: list[dict[str, Any]]
    ai_status: str
    ai_analysis: str | None
    created_at: datetime
