# AIOps Incident Management System

A modular platform designed to detect application failures, analyze logs and metrics, identify potential root causes, retrieve troubleshooting knowledge, and generate AI-assisted incident reports.

## Current status

The backend persists incidents, alerts, lifecycle events, report snapshots, and investigation snapshots in PostgreSQL. The Angular workspace supports incident triage, Alertmanager intake and deduplication, evidence links to Grafana, Loki, Tempo, deterministic Markdown/JSON reports, and curated local runbook retrieval. Prometheus, Grafana, Loki, Tempo, OpenTelemetry, and Alloy provide local observability. OpenAI advisory analysis is server-only, opt-in through `OPENAI_API_KEY`, and never performs remediation.

## Objectives

- Centralize incident evidence and investigation results.
- Correlate alerts, logs, and metrics to support root cause analysis.
- Retrieve relevant runbooks and troubleshooting guidance using RAG.
- Generate reports with evidence and suggested next steps.
- Keep feature modules and external integrations independently maintainable.

## Technology stack

FastAPI, Uvicorn, Pydantic Settings, SQLAlchemy 2.0, Psycopg 3, Alembic, Pytest, and HTTPX implement the backend. Angular 22.3.0, TypeScript, Router, HttpClient, Reactive Forms, and SCSS implement the operator workspace. Docker Compose runs the frontend, backend, PostgreSQL, monitored application, and observability services locally.

| Area | Technology |
| --- | --- |
| Backend | Python, FastAPI |
| Frontend | Angular, TypeScript |
| Persistence | PostgreSQL, SQLAlchemy, Alembic |
| Testing | Pytest, Angular Vitest |
| Containers | Docker, Docker Compose |
| Advisory analysis | OpenAI; requires a locally configured key and available quota |
| Runbook retrieval | Curated local Markdown runbooks |
| Metrics monitoring | Prometheus, Grafana, Alertmanager |
| Logs and tracing | Loki, Alloy, OpenTelemetry, Tempo |

## Repository structure

```text
backend/
  app/
    api/                 # HTTP routes and transport concerns
    core/                # Shared settings and configuration
    db/                  # Database engine, sessions, model infrastructure
    modules/
      incidents/         # Incident feature boundary
      alerts/            # Alert feature boundary
      reports/           # Report feature boundary
  migrations/            # Alembic environment and versioned schema
  tests/                 # HTTP, configuration, and isolated database tests
frontend/                # Standalone Angular dashboard and manual incident workspace
monitored-app/           # Independent local sample API and failure simulations
monitoring/              # Prometheus config and provisioned Grafana dashboard
knowledge-base/          # Curated local troubleshooting runbooks
infrastructure/          # Docker Compose service orchestration
docs/                    # Architecture and development guides
```

Empty directories contain `.gitkeep` files so Git can preserve them.

## Architecture overview

The Angular frontend communicates with FastAPI through typed API services. Backend feature modules own alert, incident, investigation, and report workflows and persist structured data in PostgreSQL. Local investigations retrieve curated Markdown runbooks deterministically; optional OpenAI analysis is advisory only and is invoked only by an explicit user action.

See [system architecture](docs/architecture.md) for component responsibilities and [local development](docs/development.md) for setup and verification.

## Run with Docker Compose

Copy the root `.env.example` to `.env`, replace every placeholder, and follow the [Compose setup guide](docs/development.md#docker-compose). From the repository root:

```bash
docker compose --env-file .env -f infrastructure/docker-compose.yml build
docker compose --env-file .env -f infrastructure/docker-compose.yml up -d --wait postgres
docker compose --env-file .env -f infrastructure/docker-compose.yml run --rm backend python -m alembic upgrade head
docker compose --env-file .env -f infrastructure/docker-compose.yml up -d --wait
```

With `FRONTEND_PORT=8080`, open `http://localhost:8080`. Nginx serves Angular and proxies `/api` to FastAPI. PostgreSQL data survives ordinary container recreation in a named volume. The guide includes health verification, logs, shutdown, migrations, and troubleshooting.

## Sample monitored application

The independent service runs at `http://localhost:8001` with the suggested Compose port. `/health` and `/api/orders` work normally; the orders are explicitly synthetic. Set `MONITORED_APP_ENABLE_FAILURE_SIMULATIONS=true` in the root Compose `.env` to enable the local-only `/simulate/error`, `/simulate/slow`, and `/simulate/db-failure` routes. Simulations are disabled by default and must not be exposed publicly.

See [sample application setup and examples](docs/development.md#sample-monitored-application) for host startup, tests, request IDs, and JSON logs. The service does not connect to the platform database or create incidents.

## Metrics monitoring

Both APIs expose `/metrics`. With suggested Compose ports, Prometheus is at `http://localhost:9090` and Grafana at `http://localhost:3000`. Set your Grafana administrator credentials in the ignored root `.env`. The **AIOps / AIOps Service Overview** dashboard and default Prometheus datasource are provisioned automatically; no manual dashboard setup is required.

See [metrics monitoring setup](docs/development.md#prometheus-and-grafana) for metric definitions, failure exercises, queries, and troubleshooting. Alertmanager delivers normalized firing and resolved alerts to the backend; the backend persists and deduplicates them as incident evidence.
