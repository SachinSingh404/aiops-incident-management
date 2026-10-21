# Local development

## Current scope

Python 3.12+ is required. The backend exposes health, alert, incident, investigation, and report APIs with interactive documentation. PostgreSQL persistence and Alembic migrations are implemented. The Angular workspace supports incident lifecycle triage, alerts, investigations, reports, and evidence links. Prometheus, Alertmanager, Grafana, Loki, Tempo, OpenTelemetry, and Grafana Alloy provide local observability. Local runbook retrieval is deterministic; the optional OpenAI advisory action requires an explicitly configured key and available project quota. Docker Compose runs the full local stack; host-based development remains available below.

See the [project overview](../README.md) and [system architecture](architecture.md).

## Install backend dependencies

From the repository root:

```bash
cd /home/rails/aiops-incident-management/backend
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
```

`requirements.txt` pins the directly used runtime and test dependencies to verified versions. Transitive dependencies are resolved by pip; this is not a complete dependency lockfile. Pytest and HTTPX support the current test suite. SQLAlchemy is pinned to the 2.0 series. Psycopg 3 (binary distribution) provides the PostgreSQL driver; Alembic manages schema changes.

## Environment configuration

Application liveness works without a database URL. To configure PostgreSQL:

```bash
# Run from backend/. Preserve an existing local file.
if [ ! -e .env ]; then cp .env.example .env; fi
```

| Variable | Default | Purpose |
| --- | --- | --- |
| `APP_NAME` | `AIOps Incident Management System` | API title and health response application name |
| `APP_ENV` | `development` | Environment label reserved for later environment-specific behavior |
| `DATABASE_URL` | Unset | PostgreSQL connection URL; required for migrations and database health |
| `BACKEND_CORS_ORIGINS` | `[]` | JSON array of explicitly allowed browser origins |
| `OPENAI_API_KEY` | Unset | Optional server-only key enabling explicit advisory analysis requests |
| `OPENAI_MODEL` | `gpt-6.2-astra` | Optional advisory model; must be available to the configured OpenAI project |

Pydantic Settings reads `backend/.env` using a path anchored to the source location. Process environment variables take precedence. Unknown dotenv keys are ignored. Restart the application after changing settings. The API version is a code-level contract (`v1`), not a deployment setting.

The root `.env.example` is the placeholder-only Compose template. Copy it to root `.env` for Compose, not to `backend/.env`. Compose injects the configured values into its containers; host-based backend development still uses `backend/.env`. Set the server port with Uvicorn's `--port` option. CORS allows only the origins configured through backend settings, with GET, POST, and PATCH requests and no browser credentials. Keep local environment files outside version control.

## Run the backend

From `backend/`, with the virtual environment activated:

```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

In another terminal:

```bash
curl --fail --silent --show-error http://127.0.0.1:8000/api/v1/health
```

Expected HTTP status: `200`. Default response:

```json
{
  "application_name": "AIOps Incident Management System",
  "status": "ok",
  "api_version": "v1"
}
```

Swagger UI is available at `http://127.0.0.1:8000/docs`, and the schema at `http://127.0.0.1:8000/openapi.json`. Health confirms process liveness only; it does not check PostgreSQL or other dependencies. Unknown routes return JSON 404 responses, unsupported methods return 405, and unexpected errors return a generic JSON 500 response with server-side logging.

## Initial incident API

The initial API provides manual incident persistence only. It does not create incidents from metrics, logs, traces, or simulated failures.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `POST` | `/api/v1/incidents` | Create a manual incident. |
| `GET` | `/api/v1/incidents` | List newest incidents; optional `limit` is 1–100 and `status`/`severity` filters are supported. |
| `GET` | `/api/v1/incidents/{id}` | Get one incident. |
| `PATCH` | `/api/v1/incidents/{id}` | Update manual triage fields, including status and severity. |
| `GET` | `/api/v1/incidents/{id}/events` | List investigation notes and manual triage history. |
| `POST` | `/api/v1/incidents/{id}/events` | Add a manual investigation note, with optional request and trace IDs. |
| `GET` | `/api/v1/incidents/summary` | Dashboard counts plus up to five active and recent incidents. |

Create a local incident after applying migrations:

```bash
curl --fail --request POST http://127.0.0.1:8000/api/v1/incidents \
  --header 'Content-Type: application/json' \
  --data '{"title":"Manual local verification","source":"manual","severity":"high"}'
```

Valid statuses are `open`, `investigating`, `resolved`, and `closed`. Valid severities are `low`, `medium`, `high`, and `critical`. Permitted status changes are: `open` to `investigating`, `resolved`, or `closed`; `investigating` to `open`, `resolved`, or `closed`; `resolved` to `open` or `closed`; and `closed` to `open` for reopening. Invalid changes return HTTP 409. The dashboard reads the summary endpoint on load and during its optional one-minute refresh cycle.

`0002` creates `incident_events`. New manual incidents receive a creation event. Status and severity updates add immutable timeline entries; notes may optionally retain a request ID and a 32-character hexadecimal trace ID. The incident detail page links to local Grafana Explore for investigation, but it does not automatically query or attach logs, metrics, or traces yet.

## Alert ingestion API

`0003` creates `alerts`. `POST /api/v1/alerts` accepts a normalized local alert payload and computes a stable fingerprint from `source`, `service_name`, and `summary`. Repeated matching alerts update one Alert record, increment `occurrence_count`, and append incident timeline evidence instead of creating duplicate incidents. The first active alert creates and links an Incident. A resolved alert updates alert state but does not automatically resolve the linked incident.

```bash
curl --fail --request POST http://127.0.0.1:8000/api/v1/alerts \
  --header 'Content-Type: application/json' \
  --data '{"source":"prometheus","summary":"Monitored app error rate is high","description":"Local verification alert.","service_name":"sample-monitored-app","severity":"high"}'
```

The response includes `deduplicated`, plus the alert and its linked incident. `GET /api/v1/alerts`, `GET /api/v1/alerts/{id}`, and `GET /api/v1/alerts?incident_id={id}` support the Angular Alert and Incident detail views. This is a normalized intake contract, not a live Prometheus webhook integration or alert rule implementation.

Stop the server with Ctrl+C. Omit `--reload` outside local development.

## PostgreSQL setup and migrations

Use a dedicated local development database and role. For a locally administered PostgreSQL server, these commands prompt for administrator authentication and a new role password rather than recording it in shell history:

```bash
createuser -h localhost -U postgres --pwprompt aiops_dev
createdb -h localhost -U postgres --owner=aiops_dev aiops_dev
```

If your server uses different administrator authentication, use your normal administrative connection. The database role needs permission to create and alter objects in the application's schema. Do not point migration or rollback experiments at a shared or production database.

Edit the copied `backend/.env` and replace every placeholder in:

```dotenv
DATABASE_URL="postgresql+psycopg://<DB_USER>:<DB_PASSWORD>@localhost:5432/<DB_NAME>"
```

Percent-encode special characters in the username/password when constructing the URL. For a containerized backend, `localhost` refers to that container; use the database's reachable hostname. Keep actual credentials in the ignored `.env` file or process environment. Remove `DATABASE_URL` entirely to run without a database; an empty or malformed URL is not valid configuration.

From `backend/`, with the virtual environment activated:

```bash
python -m alembic upgrade head
python -m alembic current
python -m alembic check
```

The existing `0001` migration creates `incidents`. Do not generate another initial migration. For subsequent model changes, register new models in `migrations/env.py`, then generate and inspect a candidate revision:

```bash
python -m alembic revision --autogenerate -m "describe schema change"
# Inspect the generated file in migrations/versions/ before applying it.
python -m alembic upgrade head
```

Offline SQL generation uses the configured dialect without connecting:

```bash
python -m alembic upgrade head --sql
```

Only in a disposable development database, test rollback with:

```bash
python -m alembic downgrade base
python -m alembic upgrade head
```

Downgrading this initial revision deletes the Incident table and its data. Migrations run explicitly; starting the API does not create tables. The Docker image includes `alembic.ini` and `migrations/` so a deployment can run `python -m alembic upgrade head` as a separate step with the same environment configuration.

After starting the API, verify both endpoints:

```bash
curl --silent --show-error -i http://127.0.0.1:8000/api/v1/health
curl --silent --show-error -i http://127.0.0.1:8000/api/v1/health/database
```

Database health returns HTTP 200 and `{"status":"healthy"}` when `SELECT 1` succeeds; missing configuration or connection/query failures return HTTP 503 and `{"status":"unhealthy"}`. It does not check whether migrations are current. Use `alembic current` and `alembic check` for schema verification. The original application endpoint remains HTTP 200 during a database outage.

## Run tests

From `backend/`:

```bash
python -m pytest -q
```

The suite covers existing health behavior, environment settings, sessions, rollback and cleanup, Incident persistence and constraints, database health and failures, and migration upgrade/downgrade and metadata consistency. Tables are created through Alembic in temporary SQLite files, never through `create_all`. No PostgreSQL server is needed for this suite; passing it alone does not verify PostgreSQL. HTTPX-backed FastAPI TestClient runs in-process. Its upstream deprecation warning is currently expected.

## Angular frontend

The frontend uses Angular **22.3.0**, standalone components, lazy Router routes, HttpClient, Reactive Forms, and SCSS. It was installed and verified with Node.js **24.18.0** and npm **11.16.0**, without a system Node.js upgrade. Angular 22 supports Node `^22.22.3`, `^24.15.0`, or `^26.0.0`; see the official [compatibility table](https://angular.dev/reference/versions). Angular packages are pinned and `package-lock.json` records the resolved dependency tree.

```bash
cd /home/rails/aiops-incident-management/frontend
node --version
npm --version
npm install
npm run build
npm test -- --watch=false
npm start -- --host 127.0.0.1 --port 4200
```

Open `http://127.0.0.1:4200/`. Later clean installs can use `npm ci` with the committed lockfile. Production output is under `frontend/dist/aiops-frontend/browser/`. Unit tests use Angular's Vitest runner and HTTP testing utilities; they do not require a live backend.

In a separate terminal, start FastAPI with local frontend origins explicitly allowed:

```bash
cd /home/rails/aiops-incident-management/backend
BACKEND_CORS_ORIGINS='["http://localhost:4200","http://127.0.0.1:4200"]' \
  .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Alternatively, set that JSON array in `backend/.env` and restart FastAPI. The backend environment example includes these local origins. Replace them with your actual origins when deploying; no production origin is hardcoded. If you copied the database placeholder URL but have not provisioned PostgreSQL, remove `DATABASE_URL` before starting. Application health does not need a database.

Verify CORS and connectivity:

```bash
curl --silent --show-error -i http://127.0.0.1:8000/api/v1/health \
  -H 'Origin: http://127.0.0.1:4200'
curl --silent --show-error -i -X OPTIONS http://127.0.0.1:8000/api/v1/health \
  -H 'Origin: http://127.0.0.1:4200' \
  -H 'Access-Control-Request-Method: GET'
```

Both should return HTTP 200 and `Access-Control-Allow-Origin: http://127.0.0.1:4200`. An unlisted origin must not receive that permission; its preflight returns HTTP 400. CORS controls browser access and is not authentication.

The dashboard calls `GET /api/v1/health` and `GET /api/v1/incidents/summary` on entry. It displays Checking, Connected, or Unavailable for application health; this indicator does not check database readiness. The check button reloads both values, and the optional Reactive Forms checkbox refreshes them every minute while the dashboard is open. Requests and timers are cleaned up when leaving the page. The Incidents workspace supports creation, filtering, lifecycle triage, local investigations, evidence links, and report navigation. The Alerts and Reports pages expose persisted normalized alerts and immutable report snapshots.

### Frontend configuration and boundaries

- `src/environments/environment.development.ts`: local API base URL, `http://127.0.0.1:8000/api/v1`.
- `src/environments/environment.ts`: production API base URL, `/api/v1`. Deployment must route `/api/` to FastAPI and support Angular route fallback to `index.html` for other application paths.
- `angular.json`: selects the development environment through build-time file replacement. `npm start` uses development; `npm run build` uses production.
- `src/app/core/`: typed health model and API service.
- `src/app/shared/components/`: reusable presentational components.
- `src/app/features/`: dashboard, incident, alert, and report workspaces.

These settings are compiled into browser assets, not loaded from shell `.env` files at runtime. Rebuild after changing production configuration. Never put credentials or secrets in frontend environment files. Environment replacement follows the official [Angular build environment guidance](https://angular.dev/tools/cli/environments).

The frontend Dockerfile builds production assets with Node 24 and serves them through Nginx. Compose supplies the backend network name used only by the Nginx reverse proxy.

## Docker Compose

Install Docker Engine/Desktop and a current Docker Compose plugin supporting `up --wait`. No host Python, Node.js, or PostgreSQL is required for the container stack. Commands below run from the repository root.

### Configure and build

```bash
cd /home/rails/aiops-incident-management
if [ ! -e .env ]; then cp .env.example .env; fi
```

Edit `.env` and replace every marker. Keep this ignored file private. Suggested local non-secret values are:

| Setting | Local value or requirement |
| --- | --- |
| `APP_ENV` | `development` |
| `FRONTEND_PORT` | `8080` (host port for Nginx) |
| `BACKEND_PORT` | `8000` (host port for API documentation/debugging) |
| `MONITORED_APP_PORT` | `8001` (host port for the independent sample API) |
| `PROMETHEUS_PORT` | `9090` (loopback-only monitoring UI) |
| `GRAFANA_PORT` | `3000` (loopback-only dashboard UI) |
| `GRAFANA_ADMIN_USER` | Your chosen initial administrator username |
| `GRAFANA_ADMIN_PASSWORD` | A password supplied locally; no default is provided |
| `MONITORED_APP_ENABLE_FAILURE_SIMULATIONS` | `false` normally; `true` for local failure exercises |
| `BACKEND_CORS_ORIGINS` | `[]` (same-origin proxy needs no CORS permission) |
| `POSTGRES_DB` | A database name, for example `aiops` |
| `POSTGRES_USER` | A local database role, for example `aiops` |
| `POSTGRES_PASSWORD` | A password you supply locally; no default is provided |
| `DATABASE_URL` | `postgresql+psycopg://<DB_USER>:<URL_ENCODED_PASSWORD>@postgres:5432/<DB_NAME>` |

The URL credentials and database must match the `POSTGRES_*` values. Use the raw password for `POSTGRES_PASSWORD`, but percent-encode reserved URL characters in `DATABASE_URL`. Single-quote dotenv values containing `$` to avoid Compose interpolation. Do not use `localhost` as the database host inside the backend container. The root template intentionally contains no runnable values or credentials.

Define this shell helper in the current terminal to keep commands concise:

```bash
dc() { docker compose --env-file .env -f infrastructure/docker-compose.yml "$@"; }
dc config --quiet
dc build
```

`config --quiet` validates without printing resolved credentials. The default project name is `aiops`; use a consistent `-p` project name on every invocation if running another stack. Shell environment variables override values in the env file, so remove stale exported settings if configuration is unexpected.

### Start and migrate

```bash
dc up -d --wait postgres
dc run --rm backend python -m alembic upgrade head
dc up -d --wait
dc ps
dc exec backend python -m alembic current
dc exec backend python -m alembic check
```

Run the migration command once per deployment, before starting dependent application workloads. It reuses the backend image and existing Alembic revisions. Migrations do not run in backend startup commands or health checks. No `create_all` calls or separate migration service are added.

PostgreSQL must be healthy before the backend starts; the backend must pass both application and database connectivity checks before Nginx starts. These checks do not prove the schema is current, which is why migration verification is explicit. Dependency conditions govern startup, not automatic recovery ordering after an outage. `restart: unless-stopped` restarts exited containers, not merely unhealthy ones.

### URLs and verification

With the suggested ports:

- Dashboard: `http://localhost:8080/`
- Direct dashboard route: `http://localhost:8080/dashboard`
- Proxied application health: `http://localhost:8080/api/v1/health`
- Proxied database health: `http://localhost:8080/api/v1/health/database`
- Backend API documentation: `http://localhost:8000/docs`
- Sample application health: `http://localhost:8001/health`
- Sample application documentation: `http://localhost:8001/docs`

```bash
curl --fail --silent --show-error http://localhost:8080/api/v1/health
curl --fail --silent --show-error http://localhost:8080/api/v1/health/database
curl --fail --silent --show-error http://localhost:8000/api/v1/health
dc exec frontend nginx -t
```

Open the dashboard and confirm Connected. In browser network tools the health request must use the frontend origin, not `http://backend:8000`. Nginx forwards `/api` requests unchanged and uses Angular's `index.html` fallback for client-side routes. API errors remain API responses rather than becoming HTML. No frontend CORS override is necessary in Compose.

### Logs, shutdown, and persistence

```bash
dc logs --tail=100 frontend backend postgres monitored-app prometheus grafana
dc logs -f backend
# Ctrl+C stops following logs, not the containers.
dc restart postgres
dc up -d --wait
dc stop
# Restart the same containers:
dc start
# Remove containers/network while retaining the database volume:
dc down
# Recreate containers with the same persisted database:
dc up -d --wait
```

The project-scoped `postgres_data` named volume stores PostgreSQL data. Ordinary restarts and `down` preserve it. `down --volumes` deletes database data and is only for an intentional reset of a disposable stack. Changing project names creates a different volume. The initialization variables apply only to an empty data directory; changing passwords in `.env` does not update an existing database role.

To check record persistence in a disposable development stack, insert a clearly labeled verification row using `dc exec postgres psql`, record its ID, restart PostgreSQL (or run `down` followed by `up` without `--volumes`), and confirm that same row remains. Delete only the verification row afterward. No manual table creation is needed; use the migrated `incidents` table.

### Troubleshooting

| Symptom | Check |
| --- | --- |
| Docker daemon unavailable or permission denied | Confirm Docker is running and your user has authorized daemon access. |
| Compose parsing/port errors | Replace all root `.env` markers; run `dc config --quiet`. |
| Host port already in use | Change `FRONTEND_PORT` or `BACKEND_PORT`; then run `dc up -d`. |
| Backend unhealthy | Inspect `dc logs backend postgres`; verify matching URL credentials, host `postgres`, and database name. |
| Schema missing | Run the one-off Alembic upgrade, then `alembic current` and `alembic check`. |
| Nginx 502 after backend recreation | Check backend health and allow up to ten seconds for Docker DNS re-resolution. |
| Dashboard shows Unavailable | Check the proxied health URL, Nginx/backend logs, and that the production Angular build uses `/api/v1`. |
| New credentials fail on an existing volume | Update the database role through administration or restore the original configuration; do not delete valuable data to reset it. |
| Missing image or dependency downloads | Check registry/network access; retry `dc build` after correcting access. |

Published ports bind to loopback for local development. PostgreSQL has no host port; access it using `dc exec postgres psql -U <DB_USER> -d <DB_NAME>`. TLS, public ingress, backups, and production credential management remain deployment work. Base image tags track their selected major/stable channels; use reviewed digest pinning when defining production releases.

Compose startup behavior follows [Docker's startup-order guidance](https://docs.docker.com/compose/how-tos/startup-order/); proxy behavior follows the [Nginx proxy documentation](https://nginx.org/en/docs/http/ngx_http_proxy_module.html#proxy_pass).

## Sample monitored application

`monitored-app/` is an independent FastAPI service with its own requirements, virtual environment, tests, and non-root Docker image. It does not import the platform backend, connect to PostgreSQL, or implement incident workflows. Orders are fixed synthetic examples labeled `simulated: true`.

### Run on the host

```bash
cd /home/rails/aiops-incident-management/monitored-app
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip check
.venv/bin/python -m pytest -q
ENABLE_FAILURE_SIMULATIONS=true .venv/bin/python -m uvicorn app.main:app \
  --host 127.0.0.1 --port 8001 --no-access-log
```

The process reads `ENABLE_FAILURE_SIMULATIONS` at application creation. Only `true` (case-insensitive) enables failure routes; absence or any other value disables them. No `.env` loader or database credentials are needed. Restart after changing the flag. Bind to loopback for local development; the simulation flag is not an authentication mechanism.

### Run with Compose

From the repository root, use the `dc` helper defined above. Replace the new root `.env.example` placeholders in your root `.env` with a port such as `8001` and an explicit `true` or `false` flag:

```bash
dc build monitored-app
dc up -d --wait monitored-app
dc logs -f --no-log-prefix monitored-app
```

Compose maps `MONITORED_APP_ENABLE_FAILURE_SIMULATIONS` to the process variable `ENABLE_FAILURE_SIMULATIONS`; it defaults to `false`. Changing the env file requires `dc up -d monitored-app` to recreate the container, not just `restart`. The service publishes only on `127.0.0.1`, uses the shared app network, and has no dependencies on other services. Other services do not wait for it. Its health check calls `/health`, so intentional simulated failures do not mark the process unhealthy. The sample is not routed through the dashboard's Nginx API proxy.

The shared Compose file requires database and Grafana administrator variables to parse even when starting only this service. To run the sample without any Compose/database configuration, use host startup above or:

```bash
docker build -t aiops-monitored-app:local monitored-app
docker run --rm -p 127.0.0.1:8001:8000 -e ENABLE_FAILURE_SIMULATIONS=true aiops-monitored-app:local
```

### Exercise the endpoints

Use these commands in another terminal. Error commands intentionally omit curl's `--fail` so you can inspect their JSON error responses.

```bash
curl -i http://localhost:8001/health
curl -i http://localhost:8001/api/orders
curl -i -H 'X-Request-ID: local-error-check' http://localhost:8001/simulate/error
curl -i 'http://localhost:8001/simulate/slow?seconds=2'
curl -i -H 'X-Request-ID: local-db-check' http://localhost:8001/simulate/db-failure
```

| Endpoint | Expected behavior with simulations enabled |
| --- | --- |
| `/health` | HTTP 200, process liveness |
| `/api/orders` | HTTP 200, explicitly synthetic orders |
| `/simulate/error` | Intentional exception, sanitized HTTP 500 |
| `/simulate/slow?seconds=2` | HTTP 200 after a non-blocking delay; defaults to 1 second |
| `/simulate/db-failure` | HTTP 503, synthetic database connection error; no real connection attempted |

All `/simulate/*` endpoints return HTTP 404 when disabled. Delay values must be finite numbers between 0 and 10 seconds inclusive; invalid values return HTTP 422 immediately. The bounded asynchronous delay keeps health requests responsive. This is a controlled development sample, not a load-testing service or a production deployment.

### Request IDs and logs

Every completed request emits one JSON application log line to stdout, including successful health checks, validation errors, and failure simulations. Fields are `timestamp` (UTC ISO 8601), `level`, `service_name`, `request_path`, `http_status`, `request_id`, `method`, and `duration_ms`. Failures also contain `error.type` and `error.message`. Levels are INFO for successes, WARNING for 4xx, and ERROR for 5xx.

A valid incoming `X-Request-ID` (1–64 ASCII letters, digits, dots, underscores, or hyphens) is preserved; missing or invalid IDs are replaced with a UUID. The response header and log entry share the same ID even on errors. Request state is local to each request, including concurrent slow/health calls. Query strings, bodies, and headers are not logged. Unexpected exception details stay in application logs; HTTP clients receive a generic error.

Uvicorn access logs are disabled to avoid duplicate plain-text request records. Uvicorn startup/shutdown messages may still appear separately; they are server lifecycle messages rather than application request logs. Prometheus now scrapes `/metrics`; JSON logs remain stdout-only and are not collected centrally. To inspect application JSON lines without Compose prefixes:

```bash
dc logs --no-log-prefix --tail=100 monitored-app
```

Tests validate endpoint status codes, delay bounds and concurrency, default-disabled behavior, request ID handling, and parsed JSON log fields. Middleware and exception behavior follow the official [FastAPI middleware](https://fastapi.tiangolo.com/tutorial/middleware/) and [error handling](https://fastapi.tiangolo.com/tutorial/handling-errors/) guidance.

## Prometheus and Grafana

The stack pins Prometheus `v3.13.5` (LTS), Grafana `13.3.2`, and Python `prometheus-client==0.26.0`. No tracing or centralized log services are added. For host-based testing, reinstall each application's requirements in its own virtual environment before running tests.

### Start and access monitoring

Add the four monitoring settings from root `.env.example` to root `.env`. Replace all placeholders; suggested ports are `9090` and `3000`. Supply your own Grafana administrator username/password, never credentials in tracked files. The credentials initialize a new Grafana database; changing `.env` does not rotate credentials in an existing Grafana volume.

From the repository root, use the `dc` helper defined in the Compose section:

```bash
dc config --quiet
dc build backend monitored-app
# On a new database, follow the existing one-off Alembic migration steps first.
dc up -d --wait
dc exec prometheus promtool check config /etc/prometheus/prometheus.yml
dc ps
```

Open:

- Backend metrics: `http://localhost:8000/metrics`
- Sample metrics: `http://localhost:8001/metrics`
- Prometheus targets: `http://localhost:9090/targets`
- Grafana: `http://localhost:3000`, using the configured administrator credentials
- Provisioned dashboard: `http://localhost:3000/d/aiops-services` (folder **AIOps**, title **AIOps Service Overview**)

Prometheus scrapes `backend:8000/metrics` and `monitored-app:8000/metrics` every 10 seconds with a 5-second timeout. Grafana's default datasource uses the internal URL `http://prometheus:9090`, never browser-side Docker hostnames. Monitoring starts independently of application availability so unavailable targets can be observed. Grafana waits only for Prometheus readiness.

### Metrics and labels

| Metric | Meaning |
| --- | --- |
| `aiops_http_requests_total` | Completed request count by `service`, `method`, and `status_code` |
| `aiops_http_request_duration_seconds` | Histogram of response completion time in seconds; exposes `_bucket`, `_sum`, `_count` |
| `aiops_http_errors_total` | Count of 4xx and 5xx responses with the same labels |
| `aiops_service_available` | Process metrics endpoint indicator, value 1 while exposed; label `service` only |
| `up{job="backend"}` / `up{job="monitored-app"}` | Prometheus-generated scrape availability: 1 on success, 0 on failure |

Service values are fixed to `backend` and `monitored-app`. Methods use a fixed standard set; other methods become `OTHER`. Status codes are bounded to 100–599, with `OTHER` for invalid values. Histogram buckets add only the fixed `le` label. There are no route/path, request ID, query, exception message, or user-data labels. Prometheus adds its configured `job` and `instance` labels.

Histograms use boundaries 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 15, and +Inf seconds. `/metrics` requests are excluded from request/error/duration statistics; health probes, validation failures, CORS requests, and unknown routes are included. Metrics registries are isolated per app instance. Counters reset on process restart; use `rate` or `increase` for time-window analysis.

Availability is process scrape reachability, not business correctness or database readiness. Use the existing database health endpoint separately. The process gauge cannot emit zero when its process is down, so the Grafana availability panel uses Prometheus `up` instead. Instruments are in-memory and assume the existing single Uvicorn worker per service; multiprocess workers require explicit client multiprocess support before scaling that way.

### Generate and inspect traffic

Set `MONITORED_APP_ENABLE_FAILURE_SIMULATIONS=true` locally and run `dc up -d monitored-app` to apply it. Then:

```bash
curl -i http://localhost:8000/api/v1/health
curl -i http://localhost:8000/not-found
curl -i http://localhost:8001/api/orders
curl -i http://localhost:8001/simulate/error
curl -i http://localhost:8001/simulate/db-failure
curl -i 'http://localhost:8001/simulate/slow?seconds=2'
curl --fail --silent --show-error http://localhost:8000/metrics
curl --fail --silent --show-error http://localhost:8001/metrics
curl --fail --silent --show-error http://localhost:9090/api/v1/targets
```

Intentional error examples return 404/500/503. Wait at least two scrapes (about 20–30 seconds) before interpreting rates; for newly appearing error series, generate more errors after the first scrape to produce a visible rate. The dashboard refreshes every 10 seconds and queries five-minute rates. A new/idle series may show gaps; the error panel displays zero while a process is available and no error series exists. Health traffic is included and can dilute service-wide quantiles.

Useful PromQL expressions:

```promql
sum by (service, status_code) (aiops_http_requests_total)
sum by (service) (rate(aiops_http_errors_total[5m]))
histogram_quantile(0.50, sum by (service, le) (rate(aiops_http_request_duration_seconds_bucket[5m])))
histogram_quantile(0.95, sum by (service, le) (rate(aiops_http_request_duration_seconds_bucket[5m])))
up{job=~"backend|monitored-app"}
```

To test outage visibility locally, run `dc stop monitored-app`, wait for a scrape, and confirm its `up` value becomes 0. Restore it with `dc up -d --wait monitored-app` and verify 1 after another scrape. This does not stop the backend or frontend.

### Provisioning, persistence, and troubleshooting

- `monitoring/prometheus/prometheus.yml` owns scrape configuration. Validate with `promtool`; restart Prometheus after editing it.
- `monitoring/grafana/provisioning/` owns the default datasource and dashboard provider.
- `monitoring/grafana/dashboards/services.json` owns the dashboard. It is read-only in Grafana; edit the file instead of relying on UI saves. Grafana polls the dashboard directory every 10 seconds; restart it after datasource provisioning changes.
- `prometheus_data` persists time series, with seven-day retention and a 1 GB retained-block limit. Head/WAL data and overhead can use additional disk space.
- `grafana_data` persists Grafana's database and users. Both volumes survive ordinary `dc down`; `down --volumes` deletes them along with PostgreSQL data.

| Symptom | Check |
| --- | --- |
| Target DOWN | Application logs and `/metrics`; verify Docker names and port 8000 in the scrape config. A successful scrape is not the same as Docker database health. |
| Dashboard has no data | Confirm both targets are UP, generate traffic, and wait for at least two scrapes. Check the dashboard time range. |
| Grafana datasource fails | Check `dc logs grafana prometheus`; the server-side datasource URL must be `http://prometheus:9090`. |
| Login fails after changing `.env` | Credentials are initialized only for a new Grafana database; rotate/reset the existing user rather than deleting valuable volumes. |
| Monitoring ports conflict | Change `PROMETHEUS_PORT` or `GRAFANA_PORT`, then recreate the services. |
| Metrics missing on the Nginx frontend port | `/metrics` is exposed on each API directly; the frontend proxy remains scoped to `/api`. |

Prometheus, Alertmanager, Grafana, Loki, Tempo, and Alloy ports bind to loopback. Metrics endpoints are unauthenticated on their existing API ports and intended for this local stack. Public deployments require access controls. Alertmanager delivers normalized alerts to the local backend; logs and traces are collected for local exploration. This stack does not automate production remediation.

Implementation references: [Prometheus histograms](https://prometheus.github.io/client_python/instrumenting/histogram/) and [Grafana provisioning](https://grafana.com/docs/grafana/latest/administration/provisioning/).

## Repository checks and next task

After initializing a standalone Git repository, use `git status --short` and `git diff --check` to review changes. Dependency environments, caches, and local `.env` files are ignored; `.env.example` files remain trackable.

Future work may add Celery/Redis, LangGraph, Qdrant semantic retrieval, and formal retrieval evaluation. These are intentionally not part of the current local stack. See the [roadmap](../README.md#development-roadmap) for scope.

Configuration and error handling follow the official [Pydantic Settings documentation](https://docs.pydantic.dev/latest/concepts/pydantic_settings/) and [FastAPI error handling documentation](https://fastapi.tiangolo.com/tutorial/handling-errors/).

Database lifecycle and migration guidance follow the official [SQLAlchemy session documentation](https://docs.sqlalchemy.org/en/20/orm/session_basics.html) and [Alembic autogenerate documentation](https://alembic.sqlalchemy.org/en/latest/autogenerate.html).
