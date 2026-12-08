# Contract Agent

**AI contract-expiry notification agent** — upload a contract PDF, extract its
fields with confidence scores, route low-confidence cases to a human operator,
schedule T-60 / T-30 / T-14 reminders, let an LLM choose the notification
channel (with a deterministic fallback), track customer responses and
opt-outs, escalate silence after 14 days, and place TCPA-guarded voice calls.

The project is a full-stack, multi-tenant system designed as a **simulation
lab**: email is captured by smtp4dev, SMS is handled by a local textbee stub,
voice placement is mocked by default, and Prometheus/Grafana/MLflow are wired
into the same Docker Compose stack.

![Stack](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Stack](https://img.shields.io/badge/FastAPI-0.115.6-009688?logo=fastapi&logoColor=white)
![Stack](https://img.shields.io/badge/Next.js-16.5.1-000000?logo=nextdotjs&logoColor=white)
![Stack](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![Stack](https://img.shields.io/badge/Kafka-3.9-231F20?logo=apachekafka&logoColor=white)

---

## Highlights

- **Contract ingestion** with SHA-256 tenant-scoped deduplication, local PDF
  storage, and `contract.ingested` Kafka events.
- **Extraction pipeline** (pdfplumber regex extractor + dormant spaCy stub)
  with per-field confidence, max-confidence aggregation, idempotent reruns,
  and `needs_review` below the `0.8` threshold.
- **Human-in-the-loop operator queue** with optimistic-lock claiming
  (`409` for the loser), approve/reject rules, keyboard navigation
  (`j`/`k`/`Enter`/`Esc`), and a full audit trail.
- **Notification scheduling and dispatch** for T-60/T-30/T-14 using
  APScheduler, idempotent upserts, consent re-checks at schedule *and*
  dispatch time, SMTP/textbee adapters, retries, and circuit breakers.
- **Inbound SMS webhook** secured in order: HMAC-SHA256 over the raw body →
  timestamp freshness (≤300s) → Redis idempotency dedup (24h) → processing.
  `STOP` revokes SMS consent immediately.
- **Escalation tracker**: sent-but-unanswered contracts older than 14 days
  escalate exactly once (open-escalation check makes reruns idempotent).
  Celery beat runs it hourly; the UI also exposes a manual scan.
- **AI channel agent**: OpenAI-compatible OpenCode endpoint, versioned
  prompts (`channel-v1`/`channel-v2`) with deterministic SHA-256 A/B
  bucketing, consent validation, and a never-500 fallback policy
  (email if consented, else SMS). Every decision is persisted, audited,
  emitted as an event, counted, and tracked to MLflow when available.
- **Voice calls** with TCPA guard order — tenant contract → voice consent →
  phone present → do-not-call registry → calling window — then AMD
  (answering-machine detection) gating TTS: only a human hears the pitch.
- **Dashboard KPIs, GDPR export/erasure, retention sweeps, and DNC
  management** endpoints plus a KPI dashboard UI.
- **Observability**: Prometheus metrics (including custom domain counters),
  a provisioned Grafana dashboard, structured logging, and request IDs.

## How it works

```mermaid
flowchart LR
    subgraph Client
        UI[Next.js frontend<br/>:3000]
    end
    subgraph Lab[Docker Compose lab]
        API[FastAPI backend<br/>:8000]
        CEL[Celery worker + beat]
        PG[(PostgreSQL 16)]
        RD[(Redis<br/>db0 cache · db1 Celery)]
        KF[(Kafka KRaft)]
        SMTP[smtp4dev<br/>SMTP :2525 · UI :8025]
        SMS[textbee stub<br/>:8080]
        MLF[MLflow<br/>:5000]
        PROM[Prometheus<br/>:9090]
        GRAF[Grafana<br/>:3001]
    end
    UI -->|REST + JWT| API
    API --> PG
    API --> RD
    API -->|contract.ingested| KF
    KF -->|lifespan consumer| API
    API --> SMTP
    API --> SMS
    API -->|fail-soft tracking| MLF
    CEL -->|beat: escalation hourly,<br/>retention daily| RD
    CEL --> API
    PROM -->|scrape /metrics| API
    GRAF --> PROM
```

Main flow:

1. **Upload** a PDF → stored locally, deduplicated by content hash, Kafka event published.
2. **Extract** fields asynchronously (Kafka consumer) or on demand (`POST /extraction/run`).
3. **Review** low-confidence fields; an operator claims and approves/rejects from the queue.
4. **Schedule** T-60/T-30/T-14 notifications daily (APScheduler, 03:00 UTC), only with active consent.
5. **Dispatch** on demand via the notifications UI/API (consent and recipient re-checked; missing data → `SKIPPED`, unknown channel → `FAILED`, never a 500).
6. **Respond**: signed SMS webhook records the reply, flips the contract to `RESPONDED`, and `STOP` revokes consent.
7. **Escalate**: 14 days of silence after a sent reminder creates one open escalation (SLA breach in UI after 24h open).
8. **Decide** (optional, agent page): the LLM picks a consented channel or the fallback policy applies; the decision is stored and tracked.
9. **Call** (optional, voice page): TCPA guards pass → AMD classifies → TTS speaks only to humans.

## Architecture

The backend follows strict **Onion + SPE** (Separated Presentation/Execution)
layering, enforced by `backend/tests/unit/test_architecture.py`:

| Layer             | Responsibility                                                                 |
| ----------------- | ------------------------------------------------------------------------------ |
| `domain/`         | Pure entities, value objects, exceptions, event topic constants. No I/O.     |
| `application/`    | Use cases, `typing.Protocol` ports, versioned prompts. Imports domain only.  |
| `infrastructure/` | SQLAlchemy repositories, channel/extractor drivers, Kafka/Redis/SMTP/LLM/MLflow/DNC adapters. |
| `interfaces/`     | FastAPI routers, Pydantic schemas, dependency providers, error envelope.     |
| `composition/`    | The only layer that imports infrastructure and constructs clients/`FastAPI()`. |
| `core/`           | Settings (12-factor), logging, Fernet encryption types.                      |

Key design decisions:

- **Tenant isolation** — tenant comes from the JWT; repositories are
  tenant-scoped, and tenant names resolve deterministically via
  `uuid5(NAMESPACE_DNS, org_name)` so `tenant_id="noxbd"` and its UUID are
  equivalent at login.
- **Encrypted PII at rest** — extracted email/phone/address/DOB use a Fernet
  `EncryptedString`; the key resolves explicit → process env → Settings/`.env`.
- **Optimistic locking** — version columns + explicit stale checks produce
  `409 CONFLICT` instead of silent overwrites (used by review edits and by
  the operator queue claim as a portable `SKIP LOCKED` equivalent).
- **Idempotency everywhere it matters** — notification upserts on
  `(contract, template, date)`, extraction reruns, webhook Redis keys,
  escalation open-checks, retention dry-runs.
- **Fail-safe agent** — LLM transport/parse/consent failures degrade to a
  deterministic fallback and are still persisted as `outcome="fallback"`.
- **Uniform error envelope** — `{error: {code, message, request_id}}` for
  every failure path; domain exceptions map to HTTP codes centrally.

## Repository map

```text
backend/
  domain/            entities, value objects, exceptions, event topics
  application/       ports (Protocols), prompts, use_cases/
  infrastructure/    repositories/, drivers/ (extractors, email, sms, voice),
                     external/ (Kafka, Redis, Celery, LLM, MLflow, DNC, templates)
  interfaces/        api/v1/ routers, schemas/, deps.py, errors.py
  composition/       container.py (wiring), app_factory.py, lifespan.py, worker.py
  core/              config.py, encryption.py, logging.py
  alembic/           migrations 0001–0003
  templates/en/      reminder/escalation templates per channel
  tests/             unit/ + integration/
frontend/
  src/app/           landing, (auth)/login+register, dashboard/*
  src/lib/           api/ clients, hooks/, schemas/ (Zod mirrors), stores/
  src/components/    base-ui based ui/ primitives + feature components
  e2e/               Playwright specs (stateful API mocks)
docker/              prometheus.yml, grafana provisioning + dashboard JSON
simulation/          textbee-stub (stdlib SMS gateway stub)
sample_contracts/    sample + gate PDFs used by tests/live checks
scripts/             seed_dev_admin.py, backdate_notification.py, grant_consent.py
docker-compose.yml   full lab (default) + optional `av` profile (ClamAV)
```

## Quick start — full Docker lab (recommended)

Prerequisites: Docker with Compose v2.

```bash
cp .env.example .env
```

Then edit `.env` and set at least:

```dotenv
ENCRYPTION_KEY=<stable Fernet key>   # required for PII fields; never rotate casually
WEBHOOK_SECRET=<dev webhook secret>  # empty disables the webhook with 503
JWT_SECRET_KEY=<change-me>           # dev default exists; override for anything shared
LLM_ADAPTER=fake                     # lab containers force fake; see Configuration
```

Generate a Fernet key with only the Python standard library:

```bash
python -c "import secrets,base64; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())"
```

Bring the lab up (first build takes a few minutes):

```bash
docker compose up -d --build
docker compose ps
```

Wait until `backend` shows `(healthy)` — its entrypoint runs
`alembic upgrade head` before starting uvicorn. Celery starts after the
backend and registers the hourly escalation scan and daily retention beat.

| Service        | URL                              | Notes                                   |
| -------------- | -------------------------------- | --------------------------------------- |
| Frontend       | http://localhost:3000            | Seeds/logs in against the lab backend   |
| Backend API    | http://localhost:8000/healthz    | OpenAPI docs at `/docs`                 |
| Grafana        | http://localhost:3001            | `admin` / value of `GRAFANA_ADMIN_PASSWORD` |
| Prometheus     | http://localhost:9090            | Target `contract-agent-api` scrapes the backend |
| MLflow         | http://localhost:5000            | Experiment `contract-agent` (fail-soft) |
| smtp4dev UI    | http://localhost:8025            | Captured email (SMTP on :2525)          |
| textbee stub   | http://localhost:8080/healthz    | SMS sends are logged by the stub        |
| Jaeger UI      | http://localhost:16686           | Collector container (app tracing not yet wired) |

### First login

On a fresh volume there are no users. Register from the UI/API (new accounts
are `viewer`), or seed the bundled local admin from the host with the repo
venv active (see `scripts/seed_dev_admin.py`; its tenant/email constants are
the maintainer's local `noxbd` dev tenant — adapt them for your own org, and
treat the password as dev-only). Promote roles by updating the `user.role`
column (`viewer` → `operator`/`admin`) for operator-only pages.

## Quick start — native development

Prerequisites: Python 3.12, Node 20.9+ (22 recommended) with Corepack/pnpm,
Docker for infrastructure.

```powershell
# 1. Infrastructure only (host ports)
docker compose up -d postgres redis kafka prometheus grafana jaeger smtp4dev

# 2. Backend (repo root, PowerShell)
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e "backend[dev]"
Copy-Item .env.example .env        # then set ENCRYPTION_KEY (+ LLM_ADAPTER=fake for local runs)
python -m alembic -c backend/alembic.ini upgrade head
$env:LLM_ADAPTER = "fake"          # session override; skips the OpenCode token fail-fast
uvicorn backend.main:app --reload --port 8000

# 3. Frontend (second tab)
cd frontend
corepack enable
pnpm install
pnpm dev
```

Notes:

- Run uvicorn from the repo root: the `backend` package uses absolute imports
  (`uvicorn backend.main:app`).
- The backend refuses to start with `LLM_ADAPTER=opencode` and no
  `OPENCODE_API_TOKEN` (fail-fast by design).
- Stop stale host servers before starting new ones — a single Kafka consumer
  process should own the extraction group, and a stale dev server on :3000
  makes Playwright reuse the wrong server.
- `NEXT_PUBLIC_API_BASE_URL` (frontend build-time) defaults to
  `http://localhost:8000`.

## Try the main flow

1. Sign in, open **Contracts → New**, and upload `sample_contracts/sample-contract.pdf`.
2. Watch fields populate (Kafka consumer), fix any low-confidence values, then
   approve from **Review queue** (keyboard: `j`/`k` to move, `Enter` to
   claim/approve, `Esc` to close).
3. In **Notifications**, run the schedule scan and send a reminder; inspect
   the captured email in smtp4dev.
4. Simulate a customer reply with a correctly signed webhook (fresh
   idempotency key per attempt — keys deduplicate for 24h):

   ```powershell
   $ts = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
   $body = @{ contract_id = "<contract-uuid>"; from = "+442079460958"; text = "YES please renew"; message_id = "demo-1" } | ConvertTo-Json
   $hmac = [System.Security.Cryptography.HMACSHA256]::new([Text.Encoding]::UTF8.GetBytes($env:WEBHOOK_SECRET))
   $sig = ($hmac.ComputeHash([Text.Encoding]::UTF8.GetBytes($body)) | ForEach-Object { $_.ToString("x2") }) -join ""
   Invoke-RestMethod -Uri http://localhost:8000/api/v1/webhooks/textbee/inbound -Method Post -Body $body -ContentType "application/json" -Headers @{ "X-Signature" = $sig; "X-Timestamp" = "$ts"; "X-Idempotency-Key" = "demo-1" }
   ```

5. To see an escalation immediately instead of waiting 14 days, age a sent
   notification and run the scan:

   ```powershell
   .\.venv\Scripts\python.exe scripts\backdate_notification.py <contract-uuid>
   # then: Escalations page → Run scan (or wait for the hourly Celery beat)
   ```

6. In **Agent decisions**, run a decision for a contract/template and watch the
   persisted outcome (LLM vs fallback), prompt version, and model.
7. For voice, grant consent first (ingest only records EMAIL consent), then
   place a mock call from **Voice calls**:

   ```powershell
   .\.venv\Scripts\python.exe scripts\grant_consent.py <contract-uuid> voice
   ```

## Configuration

All backend settings are declared in `backend/core/config.py` and loaded
from environment variables / the repo-root `.env` file (see `.env.example`
for the full annotated list).
Inside the Compose lab, service-to-service hosts are overridden automatically
(`postgres`, `redis`, `kafka`, `smtp4dev`, `textbee-stub`, `mlflow`).

| Group       | Variables                                                                 | Notes                                                   |
| ----------- | ------------------------------------------------------------------------- | ------------------------------------------------------- |
| App         | `APP_NAME`, `APP_ENV`, `APP_DEBUG`, `API_V1_PREFIX`, `CORS_ORIGINS`       | `CORS_ORIGINS` is a raw comma-separated string by design |
| JWT         | `JWT_SECRET_KEY`, `JWT_ALGORITHM`, token expiries                         | Change the secret outside local dev                     |
| Postgres    | `POSTGRES_HOST/PORT/USER/PASSWORD/DATABASE`, `DATABASE_URL_OVERRIDE`      | Override wins when set (tests/Alembic)                  |
| Redis       | `REDIS_CACHE_URL` (db0), `REDIS_QUEUE_URL` (db1)                          | Cache/idempotency vs Celery broker+results              |
| Kafka       | `KAFKA_BOOTSTRAP_SERVERS`, `KAFKA_CONSUMER_ENABLED`, `KAFKA_CONSUMER_GROUP_ID` | Consumer runs in lifespan; one process per group advised |
| Extraction  | `EXTRACT_CONFIDENCE_THRESHOLD` (default `0.8`)                            | Below → `needs_review`                                  |
| Scheduling  | `SCHEDULE_SCAN_HOUR_UTC/MINUTE_UTC` (03:00), `ESCALATION_RESPONSE_WINDOW_DAYS` (14) | APScheduler daily; Celery hourly escalation beat |
| LLM         | `LLM_ADAPTER` (`fake`/`opencode`), `OPENCODE_API_TOKEN`, `LLM_MODEL`, `LLM_BASE_URL`, `PROMPT_AB_SPLIT` | `opencode` without a token fails fast                   |
| Email/SMS   | `EMAIL_*`, `TEXTBEE_BASE_URL`, `TEXTBEE_API_KEY`                          | Lab: smtp4dev on :25 internally, textbee stub           |
| Voice       | `VOICE_MOCK` (default `true`), `VOICE_WINDOW_START_HOUR/END_HOUR` (8–21)  | Window is `[start, end)` in UTC                         |
| Security    | `ENCRYPTION_KEY`, `WEBHOOK_SECRET`, rate limits, `TENANT_HEADER`          | Empty `WEBHOOK_SECRET` → webhook returns 503            |
| Compliance  | `DNC_CSV_PATH`, `GDPR_RETENTION_CONTRACT_DAYS` (2555), `..._AUDIT_DAYS` (730), `..._NOTIFICATION_DAYS` (365) | Retention job + admin endpoint |
| MLflow      | `MLFLOW_TRACKING_URI`                                                     | Fail-soft: empty run id when unreachable                |
| Uploads     | `DATA_DIR`, `SKIP_VIRUS_SCAN`, `UPLOAD_MAX_BYTES`                         | Scanner is a stub (EICAR when enabled)                  |

## API map

Base path `/api/v1` (except health/metrics). Most routes require a Bearer JWT;
operator routes additionally require `operator`/`admin`, erasure and retention
require `admin`.

| Area          | Endpoints                                                                                  |
| ------------- | ------------------------------------------------------------------------------------------ |
| Auth          | `POST /auth/register`, `POST /auth/login`, `POST /auth/refresh`, `POST /auth/logout`, `GET /auth/me` |
| Contracts     | `POST /contracts/upload`, `POST /contracts/ingest`, `GET /contracts`, `GET /contracts/{id}`, `DELETE /contracts/{id}` |
| Extraction    | `GET /extraction/fields`, `POST /extraction/run`, `PATCH /extraction/fields/{id}`          |
| Operator      | `GET /operator/queue`, `GET /operator/contracts/{id}`, `GET .../audit`, `POST /operator/queue/claim`, `PATCH .../approve`, `PATCH .../reject` |
| Notifications | `GET /notifications`, `GET /notifications/stats/daily`, `POST /notifications/schedule/run`, `POST /notifications/{id}/send` (202) |
| Webhooks      | `POST /webhooks/textbee/inbound` (HMAC + timestamp + idempotency)                          |
| Escalations   | `GET /escalations`, `POST /escalations/scan`, `PATCH /escalations/{id}/resolve`            |
| Agent         | `POST /agent/decide`, `GET /agent/decisions`                                               |
| Voice         | `POST /voice/call`, `GET /voice/calls?contract_id=`                                        |
| Dashboard     | `GET /dashboard/kpis`                                                                      |
| GDPR          | `GET /gdpr/contracts/{id}/export`, `DELETE /gdpr/contracts/{id}`, `POST /gdpr/retention/run`, `GET/POST /gdpr/dnc` |
| Health        | `GET /healthz`, `/readyz`, `/health/db|kafka|redis|llm`, `GET /metrics`                    |

Kafka topics: `contract.ingested`, `fields.extracted`, `field.needs_review`,
`operator.reviewed`, `notification.sent`, `notification.failed`,
`customer.responded`, `escalation.triggered`, `agent.decision`,
`voice.call_completed`.

## Testing & quality gates

Last verified baseline (B12): **187 backend tests, 94.80% coverage**, Ruff and
strict mypy clean over 151 files; **19 Playwright tests** passing.

```powershell
# Backend (repo root)
.\.venv\Scripts\python.exe -m pytest backend/tests -q --cov=backend --cov-fail-under=85 -p no:cacheprovider
.\.venv\Scripts\ruff.exe check backend
.\.venv\Scripts\ruff.exe format --check backend
.\.venv\Scripts\mypy.exe --config-file backend/pyproject.toml backend
docker compose config -q

# Frontend (frontend/)
pnpm exec eslint src e2e
pnpm run build
pnpm exec playwright test --workers=1
```

Notes:

- `mypy` must be pointed at the config file from the repo root
  (`--config-file backend/pyproject.toml`); a bare `mypy backend` misses it.
- Run Playwright serially after a cold `.next` build: parallel workers can
  exceed navigation timeouts on first route compile. Warm parallel runs are
  fine.
- Playwright API mocks for mutation flows are intentionally **stateful**
  (static mocks resurrect stale data after invalidation), and sub-path routes
  need `**` globs (`*` does not cross `/`).
- GitHub Actions (`.github/workflows/ci.yml`) runs the backend gate: Ruff,
  strict mypy, pytest with the ≥85% coverage floor, an Alembic SQLite smoke,
  and `docker compose config -q`.

## Observability & simulation lab

- **Prometheus** scrapes `backend:8000/metrics` in the lab. Custom collectors
  include `notifications_sent_total{channel,status}`,
  `escalations_total`, `agent_decisions_total{outcome}`,
  `voice_calls_total{amd_result}`, and the extraction confidence histogram.
- **Grafana** is provisioned from `docker/grafana/` with a Prometheus
  datasource and the *Contract Agent API* dashboard (request rate/duration,
  notification, escalation, and agent counters).
- **MLflow** tracking is REST-based and fail-soft: decisions log params
  (channel, outcome, prompt version, model, template) and temperature when
  the server is reachable, otherwise `mlflow_run_id` stays empty.
- **Simulation**: smtp4dev captures all email; the textbee stub logs SMS
  sends; `scripts/backdate_notification.py` ages notifications for escalation
  demos; `scripts/grant_consent.py` records operator-attested consent;
  `sample_contracts/` holds the fixture/gate PDFs.
- **ClamAV** is available as an optional profile (`docker compose --profile av up clamav`);
  the backend scanner is currently a stub (EICAR detection when enabled), so
  wire it before relying on real AV verdicts.

## Security & compliance notes

- Passwords: Argon2 hashes; login runs a dummy verify for unknown users.
- Tokens: short-lived access tokens, rotating refresh tokens with a Redis
  revocation blacklist; role checks (`viewer`/`operator`/`admin`) on routes.
- Webhook: constant-time HMAC comparison over the raw body, ≤300s freshness,
  24h idempotency keys; unmatched messages return `200` to stop retry loops.
- Consent is enforced at schedule time, dispatch time, and voice placement;
  `STOP` revokes SMS consent and blocks later sends.
- Voice: DNC registry (CSV, last-10-digits matching), UTC calling window,
  AMD fail-safe (any Whisper failure classifies as voicemail — no pitch is
  played into a machine), and a 5s cap for machine answers.
- GDPR: tenant-scoped export bundles, admin-only hard erasure (children
  first, in one transaction, with a `gdpr.erased` audit retained), and
  retention sweeps with dry-run counting.
- Dev-stage caveat: the frontend mirrors the access token into a JS-readable
  cookie/localStorage for the route guard. That is an XSS risk accepted for
  local development only — production must move to `httpOnly` cookies set by
  the backend; the API JWT check remains the real security boundary.

## Known limitations & hardening backlog

- **Voice is mock-first**: `VOICE_MOCK=true` by default. Real mode lazy-imports
  pyVoIP/Whisper/gTTS (not pinned dependencies) and refuses to fake success
  without a configured SIP provider.
- **Dispatch is synchronous in-request** (`202` after attempt). Celery owns
  the escalation/retention beats; queueing dispatch itself is future work.
- **Scheduler does not call the LLM**: `DispatchNotification` uses the
  scheduled channel; agent decisions are an explicit, persisted step.
- **spaCy extractor is a dormant stub** until a model is pinned; pdfplumber is
  the working extractor.
- **Synchronous SQLAlchemy behind async use-case signatures** is a known
  dev-skeleton tradeoff (evaluate `asyncio.to_thread` offload before scaling).
- **Kafka publishing is commit-then-publish** with compensating soft-delete;
  a transactional outbox is the production hardening path.
- **`/health/llm` is a config probe**, not a live HTTP probe.
- **Jaeger container only**: OpenTelemetry instrumentation is not wired yet.
- **Upload limits are per-IP**, not per-user.

## Development

Adding a feature follows the house recipe:

1. Domain types first (pure Python; no I/O, no framework imports).
2. Port (`Protocol`) + use case, tested with fakes.
3. Infrastructure adapter implementing the port.
4. Wire it only in `composition/`.
5. Router + schema in `interfaces/`; providers in `interfaces/deps.py`.
6. Unit + integration tests; update docs; run the full gate above.

House rules worth knowing: absolute imports (`backend.…`), uvicorn from the
repo root, PowerShell-first commands on Windows, and one Kafka consumer
process per consumer group when running native dev servers.

## Project status

Built stage-by-stage (B1–B12 backend, F1–F11 frontend, DOCKER-D lab) with a
gate at every step: code was pre-verified in temp copies, then the owner ran
the commands natively and pasted evidence before the next stage began. The
implementation is complete through **B12 (cleanup + verification)**; the
remaining stages are documentation polish (this README, then the final
save-game/verification pass).
