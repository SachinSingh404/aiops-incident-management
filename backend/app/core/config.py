"""Environment-based application settings."""

from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = Field(default="AIOps Incident Management System", min_length=1)
    app_env: str = "development"
    backend_cors_origins: list[str] = Field(default_factory=list)
    # Empty outside Compose: tracing stays local until an OTLP collector is configured.
    otel_exporter_otlp_traces_endpoint: str | None = None
    # Local-only public URLs used in investigation evidence returned to the UI.
    # They are public configuration, not credentials.
    grafana_explore_url: str = "http://localhost:3000/explore"
    grafana_service_dashboard_url: str = "http://localhost:3000/d/aiops-services/aiops-service-overview"
    prometheus_url: str = "http://localhost:9090"
    # Optional so process liveness can run before database provisioning.
    database_url: SecretStr | None = None
    # Optional: AI investigation is unavailable unless explicitly configured locally.
    openai_api_key: SecretStr | None = None
    openai_model: str = "gpt-6.2-astra"
