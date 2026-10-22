"""Persisted investigation snapshots derived from local evidence and runbooks."""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, JSON, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.config import Base


class Investigation(Base):
    __tablename__ = "investigations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    incident_id: Mapped[int] = mapped_column(ForeignKey("incidents.id", ondelete="CASCADE"), index=True)
    mode: Mapped[str] = mapped_column(String(32), default="deterministic_retrieval")
    summary: Mapped[str] = mapped_column(Text)
    findings: Mapped[list] = mapped_column(JSON)
    sources: Mapped[list] = mapped_column(JSON)
    context: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    ai_status: Mapped[str] = mapped_column(String(32), server_default="not_requested")
    ai_analysis: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
