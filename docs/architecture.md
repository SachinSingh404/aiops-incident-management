# System architecture

## Scope and status

This document describes the local architecture through the current implementation. FastAPI, Angular, PostgreSQL, alert normalization, Alertmanager delivery, incident lifecycle workflows, reports, evidence links, and local runbook investigations are implemented. Prometheus, Grafana, Loki, Tempo, OpenTelemetry, and Alloy provide local observability. An OpenAI adapter can generate advisory text from minimized investigation evidence when locally configured; it cannot take remediation actions. Workers, LangGraph, and Qdrant remain future work.

The system starts as a monorepo with a modular backend. Feature boundaries do not require separate services. Deployment units can be separated when operational needs justify them.

## Components

| Component | Responsibility |
| --- | --- |
| Angular frontend | Present alerts, incidents, evidence, and reports through backend APIs. |
| FastAPI backend | Validate requests, coordinate feature workflows, and enforce access policies. |
| PostgreSQL | Store authoritative structured alert, incident, investigation, and report records. |
| SQLAlchemy / Alembic | Provide persistence mappings, transaction support, and versioned schema migrations. |
| Celery / Redis | Execute asynchronous investigations and support task dispatch. Planned for a later phase. |
| LangGraph | Coordinate investigation steps and state transitions. Planned for a later phase. |
| OpenAI | Generate optional, server-side advisory analysis from minimized investigation evidence. Implemented; requires a local API key and available quota. |
| Local runbook retrieval | Match curated Markdown runbooks to saved incident evidence. Implemented; Qdrant semantic retrieval is future work. |
| Prometheus / Grafana | Scrape application metrics and provision a service overview dashboard. Implemented. |
| OpenTelemetry / Tempo / Alloy / Loki | Export, collect, and inspect local traces and logs; incident evidence includes safe public links. Implemented for Compose. |
| Monitored application | Provide controlled failure scenarios for development and validation. |
| Docker / Docker Compose | Build the frontend/backend images and run them with PostgreSQL for local development. |

## Backend boundaries

- `app/api/`: HTTP routes, transport validation, API versioning, and request dependency wiring. Routes delegate workflows to feature modules.
- `app/core/`: shared settings and cross-cutting configuration; no domain rules.
- `app/db/`: database engine, session lifecycle, shared model infrastructure, and transaction utilities.
- `app/modules/incidents/`: incident lifecycle, investigation associations, and incident state ownership.
- `app/modules/alerts/`: alert intake, normalization, deduplication, and coordination of incident associations.
- `app/modules/reports/`: report assembly, report versions, and evidence references.
- `migrations/`: Alembic environment and reviewed schema migrations.
- `tests/`: HTTP, configuration, session lifecycle, model, and migration tests.

Routes are registered by `app/api/router.py`. Shared settings are loaded from environment variables or an optional `backend/.env`; the root configuration template supplies Compose service configuration. `app/db/config.py` defines the shared metadata, lazy engine builder, and `SessionLocal` factory. The optional database URL remains in shared settings. Startup builds a pool without opening a connection; only database operations acquire connections.

Dependencies should flow from API handlers to module services and then to explicit persistence or external-service interfaces. Shared infrastructure must not import API routes. Cross-module access should use defined service interfaces rather than another module's persistence internals. Keep transaction ownership explicit and avoid circular imports.

Future workers and AI workflows should use the same module service boundaries as synchronous entry points. Keep provider-specific SDK types inside adapters. Add adapter directories when implementing integrations.

## Implemented local investigation flow

1. Prometheus or Alertmanager sends a normalized alert to the backend, or an operator creates an incident manually.
2. The backend persists the alert, incident, and lifecycle timeline. Repeated alerts are deduplicated by a stable fingerprint.
3. An operator explicitly creates an investigation. The backend snapshots saved alerts and timeline evidence and ranks curated Markdown runbooks with deterministic local term matching.
4. An optional explicit AI action sends minimized investigation evidence to OpenAI. It records advisory text or a safe status such as `rate_limited`; it performs no remediation.
5. A report snapshots the saved incident, alerts, timeline, and investigations immutably. The frontend exposes triage, evidence links, reports, and investigations.

Celery/Redis, LangGraph, and Qdrant semantic retrieval are not substitutes for this completed local path; they are separate future architecture work and are not present in the local stack.

## Data and operational boundaries

PostgreSQL is the source of truth for structured incident data. Qdrant will hold derived retrieval indexes, not authoritative incident records. Redis supports background execution and must not be the durable incident store. Curated source material belongs in `knowledge-base/`; generated indexes and runtime telemetry do not belong in Git.

The frontend communicates with the backend rather than directly with databases, queues, or LLM providers. Secrets remain server-side and outside version control. Before LLM integration, define evidence minimization, sensitive-data redaction, access controls, and retention policies. Treat retrieved documents and logs as untrusted input, not instructions authorizing production actions.

`monitoring/` contains Prometheus scraping and Grafana provisioning configuration. `infrastructure/docker-compose.yml` owns the implemented local container stack.

## Current HTTP behavior

`GET /api/v1/health` returns `application_name`, `status` (`ok`), and `api_version` (`v1`). This is process liveness only, not database or dependency readiness. The API version is defined with the route prefix so the response and URL stay consistent. Invalid settings fail application initialization. Standard FastAPI HTTP and validation errors are retained; unexpected exceptions are logged server-side and return a generic JSON 500 response.

## Implemented database architecture

The application lifespan owns its engine and disposes the pool on shutdown. Each app instance has its own engine, avoiding global bindings between tests or deployments. `get_db` creates a request-scoped session using `SessionLocal`, rolls back on exceptions, and always closes the session. Closing returns connections to the pool and rolls back uncommitted work. Callers own explicit commits; no dependency automatically commits.

PostgreSQL uses the synchronous `postgresql+psycopg` driver, pool pre-ping, a five-second pool checkout timeout, and a five-second connection timeout. SQLite is supported for isolated tests. The URL is stored as a Pydantic secret and is not included in health responses. Missing configuration leaves the session unbound: application liveness still works, while database health reports unavailable. Malformed or unsupported URLs are configuration errors and fail startup.

`Incident` owns the `incidents` table: integer primary key; required title, source, status, and severity; nullable description; and timezone-aware PostgreSQL timestamps. `IncidentEvent` owns immutable manual timeline entries linked to an incident with a cascading foreign key. Events support a note plus optional request and trace identifiers, or record a status/severity transition. `Alert` owns normalized monitoring signals, a stable unique fingerprint, occurrence count, evidence identifiers, and its required linked Incident. Repeated active alerts append timeline evidence, reopen a terminal incident, and raise its severity only when the incoming alert is higher. Resolved alerts do not close incidents automatically. Status and severity have application and server defaults of `open` and `medium`. Named check constraints reject blank required strings. Workflow state enums are intentionally deferred. PostgreSQL enforces string lengths; SQLite does not reproduce all PostgreSQL type behavior.

Both timestamps receive server-generated creation values. SQLAlchemy writes `updated_at` on updates; direct SQL writers must set it themselves. There is no database update trigger. SQLite timestamps do not preserve PostgreSQL timezone semantics.

Alembic imports feature models to populate the shared metadata and reads the same environment settings as the API. It owns all table creation, including in tests. The application never calls `create_all`. Initial revision `0001` creates the Incident table; its downgrade drops that table and its data. Review autogenerated revisions before applying them. Migration execution is an explicit deployment step, not an application startup action.

`GET /api/v1/health/database` executes `SELECT 1` synchronously in FastAPI's worker thread pool. It returns HTTP 200 with `{"status":"healthy"}` or HTTP 503 with `{"status":"unhealthy"}` on SQLAlchemy connection/query failures or missing configuration. It exposes no exception text and does not verify schema version. The original liveness endpoint performs no database query.

## Implemented frontend foundation

The standalone Angular application separates shared API models/services, reusable components, and lazy-loaded dashboard, incident, alert, and report features. HttpClient calls the configured FastAPI workflows. The dashboard uses signals for connection and data state plus a Reactive Forms control for optional refresh. The incident workspace supports manual creation, filtering, lifecycle triage, investigations, evidence links, and report navigation. Reports can be generated and exported as immutable Markdown or JSON snapshots.

Development uses a direct browser request to the local FastAPI origin. The backend permits only explicitly configured CORS origins; the default list is empty. The production Angular build uses a same-origin API path, routed by the Nginx container in Compose. Angular environment files are build-time public configuration, not secret storage. PostgreSQL models and migrations are unchanged by frontend initialization.

## Docker Compose deployment

```text
Browser → localhost:FRONTEND_PORT → Nginx (frontend)
                                    ├─ Angular static files / SPA route fallback
                                    └─ /api/... → backend:8000 → postgres:5432
Developer → localhost:BACKEND_PORT → FastAPI docs and direct API
```

Only Nginx resolves the Docker-only `backend` name; browser code keeps the existing `/api/v1` URL. Nginx preserves API paths and errors and re-resolves the backend through Docker DNS after container replacement. Browser requests are same-origin, so Compose defaults to an empty CORS allowlist. Host-based Angular development retains its existing configurable CORS setup.

A shared bridge network connects the frontend, backend, PostgreSQL, and independent monitored application. PostgreSQL 16 stores its data in the project-scoped `postgres_data` volume and publishes no host port. Frontend and backend host ports bind to loopback and are environment-configurable. Node builds Angular with the lockfile; only production assets enter the Nginx runtime image. The existing non-root backend image is reused unchanged.

Health-gated startup orders PostgreSQL, backend, then frontend. PostgreSQL checks TCP readiness; backend checks both existing health endpoints; frontend checks Nginx serves its static entry point. None of these checks runs migrations or verifies migration state. Alembic executes as an explicit, one-off backend container command before bringing up the full application. Existing models and revisions remain unchanged.

Compose consumes the root ignored `.env`, while host backend development uses `backend/.env`. Credentials are runtime environment values, never Docker build arguments or frontend assets. Database URL credentials must match PostgreSQL initialization values. This is local development orchestration; TLS, backups, secret management, and production deployment policy remain separate work.

## Sample monitored application

`monitored-app/` is a separate FastAPI process and image. It serves synthetic orders and opt-in, local-only error, delay, and database-outage simulations. It has no database driver, imports from the platform backend, or dependency on PostgreSQL. The fourth Compose service publishes a loopback-only port (default 8001), has its own liveness check, and does not participate in the platform startup dependency chain.

Request middleware assigns or validates correlation IDs and emits JSON application logs to stdout. Error handlers preserve HTTP status semantics while keeping unexpected diagnostics out of client responses. Simulated slow requests use bounded asynchronous delays; database failures are synthetic exceptions. Prometheus scrapes its metrics. No incident generation, centralized log pipeline, tracing, or AI functionality is implemented.

## Metrics monitoring

Both independently built FastAPI services install a small local ASGI instrumentation module and expose `/metrics`. A separate registry per application prevents cross-instance test contamination. The middleware observes response completion, records 4xx/5xx and unhandled failures, excludes metrics scrapes, and limits labels to fixed service, normalized method, and bounded status code values. No request paths or correlation IDs become labels. The identical small modules preserve independent Docker build contexts rather than introducing a shared packaging layer.

Prometheus scrapes the two Docker service names every ten seconds and stores data in a named volume. It does not depend on healthy application containers, allowing it to report outages. Grafana waits for Prometheus and uses provisioned, read-only datasource/dashboard files; its database has a separate persistent volume. Both monitoring UIs publish loopback-only ports. Existing database migrations and platform startup dependencies are unchanged.

The service overview contains request rate, HTTP errors, histogram-derived p50/p95, and scrape availability. Process availability is distinct from database readiness; Prometheus `up` is the authoritative scrape failure signal. Application gauges cannot report zero once the process has stopped. In-memory application metrics currently assume one worker per container. No alert routing or automatic incident generation is implemented.
