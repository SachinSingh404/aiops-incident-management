# AIOps – Agentic AI-Based Production Incident Management System

A modular platform designed to detect application failures, analyze logs and metrics, identify potential root causes, retrieve troubleshooting knowledge, and generate AI-assisted incident reports.

## Current status

**Local implementation through Phase 5.** The backend persists incidents, alerts, lifecycle events, report snapshots, and local investigation snapshots in PostgreSQL. The Angular workspace supports incident triage, Alertmanager intake and deduplication, evidence links to Grafana/Loki/Tempo, deterministic Markdown/JSON reports, and curated local runbook retrieval. Prometheus, Grafana, Loki, Tempo, OpenTelemetry, and Alloy provide local observability. OpenAI advisory analysis is server-only, opt-in through `OPENAI_API_KEY`, and never performs remediation.

## Objectives

- Centralize incident evidence and investigation results.
- Correlate alerts, logs, and metrics to support root cause analysis.
- Retrieve relevant runbooks and troubleshooting guidance using RAG.
- Generate reports with evidence and suggested next steps.
- Keep feature modules and external integrations independently maintainable.

## Technology stack

FastAPI, Uvicorn, Pydantic Settings, SQLAlchemy 2.0, Psycopg 3, Alembic, Pytest, and HTTPX are installed for the backend foundation. Angular 22.3.0, TypeScript, Router, HttpClient, Reactive Forms, and SCSS provide the frontend foundation. Docker Compose builds Angular/Nginx and FastAPI images and runs them with PostgreSQL. Other integrations remain planned.

| Area | Technology | Delivery stage |
| --- | --- | --- |
| Backend | Python, FastAPI | Application foundation |
| Frontend | Angular, TypeScript | Application foundation |
| Persistence | PostgreSQL, SQLAlchemy, Alembic | Application foundation |
| Backend testing | Pytest | Application foundation |
| Containers | Docker, Docker Compose | Application foundation |
| Background jobs | Celery, Redis | Not yet implemented |
| Agent orchestration | LangGraph | Not yet implemented |
| LLM providers | OpenAI | Implemented; requires local key/quota |
| RAG | Local curated runbook retrieval | Implemented; Qdrant not yet implemented |
| Metrics monitoring | Prometheus, Grafana | Implemented |
| Distributed tracing | OpenTelemetry / Tempo | Implemented for the local Compose stack |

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

See [system architecture](docs/architecture.md) for responsibilities and planned data flow, and [local development](docs/development.md) for setup and verification.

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

See [metrics monitoring setup](docs/development.md#prometheus-and-grafana) for metric definitions, failure exercises, queries, and troubleshooting. Monitoring covers request rates, errors, latency, and scrape availability; it does not create incidents or alerts.

## Development roadmap

1. **Project foundation (complete):** directories, documentation, ignore rules, and configuration template.
2. **Application foundation (in progress):** initialize FastAPI and Angular, define database models and migrations, add tests and local Docker Compose services.
3. **Incident workflows:** implement alert intake, incident lifecycle, and basic reports.
4. **Observability and background processing:** integrate the monitored application, Prometheus, OpenTelemetry, Celery, and Redis.
5. **AI investigation and retrieval (complete for local deterministic retrieval):** local evidence/runbook retrieval, persisted investigation snapshots, report evidence snapshots, and an opt-in OpenAI advisory adapter are implemented. Qdrant semantic retrieval, asynchronous orchestration, LangGraph, and retrieval evaluation remain future, separately scoped work.
6. **Local hardening (complete baseline):** regression coverage, configuration diagnostics, documentation, and end-to-end verification are included. Production deployment remains outside current scope.

Later stages are planned work, not available functionality. Automated production remediation is outside the current scope.
