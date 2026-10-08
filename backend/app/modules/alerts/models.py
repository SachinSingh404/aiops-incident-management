"""Persistence model for normalized monitoring alerts."""

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.config import Base


class Alert(Base):
    __tablename__ = "alerts"
    __table_args__ = (
        # Keep the model name identical to the Alembic-created constraint. SQLite
        # otherwise reflects it as an unnamed constraint during autogeneration.
        UniqueConstraint("fingerprint", name="uq_alerts_fingerprint_unique"),
        CheckConstraint("length(trim(source)) > 0", name="source_not_blank"),
        CheckConstraint("length(trim(summary)) > 0", name="summary_not_blank"),
        CheckConstraint("length(trim(service_name)) > 0", name="service_name_not_blank"),
        CheckConstraint("length(trim(severity)) > 0", name="severity_not_blank"),
        CheckConstraint("status IN ('active', 'resolved')", name="status_valid"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    fingerprint: Mapped[str] = mapped_column(String(64))
    source: Mapped[str] = mapped_column(String(100))
    summary: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text)
    service_name: Mapped[str] = mapped_column(String(100))
    severity: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(32), default="active", server_default="active")
    occurrence_count: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    incident_id: Mapped[int] = mapped_column(ForeignKey("incidents.id"), index=True)
    request_id: Mapped[str | None] = mapped_column(String(128))
    trace_id: Mapped[str | None] = mapped_column(String(32))
    evidence_url: Mapped[str | None] = mapped_column(String(2048))
    first_received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
