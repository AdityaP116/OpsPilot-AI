# OpsPilot AI

**The AI On-Call Engineer: Watch → Root-Cause → Fix → Prove It Worked**

[![Python](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688.svg)](https://fastapi.tiangolo.com/)
[![Next.js](https://img.shields.io/badge/Next.js-15.5-black.svg)](https://nextjs.org/)
[![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2.x-red.svg)](https://www.sqlalchemy.org/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-Neon-336791.svg)](https://neon.tech/)

OpsPilot AI is an autonomous on-call engineering platform that monitors running services, detects anomalies deterministically, investigates root causes using Google Gemini with read-only repository and telemetry tools, proposes and validates code patches in isolation, opens gated GitHub Pull Requests, verifies post-remediation recovery, and generates data-backed postmortems.

---

## Overview

- **Problem**: On-call engineers spend hours correlating metrics, logs, and code across disconnected tools during production incidents.
- **Solution**: OpsPilot AI automates the full incident lifecycle (`WATCH → ROOT-CAUSE → FIX → PROVE IT WORKED`) while keeping humans in the loop via explicit approval gates.
- **Intended Users**: SREs, backend engineers, and platform teams managing FastAPI/Python microservices.

---

## Key Features

### Implemented
- **Deterministic Incident Detection**: Rolling-window evaluation of request error rates and interval average latency (`http_request_latency_sum_ms`), severity classification, duplicate open-incident suppression, and direct recovery detection.
- **Target Availability Monitoring**: Consecutive failure (`TIMEOUT`, `UNREACHABLE`, `INVALID_METRICS`) and consecutive recovery thresholds with persisted availability incidents.
- **AI Root-Cause Investigation**: `GeminiInvestigationService` (structured JSON output) and `ToolInvestigatorService` (bounded read-only toolbox with strict citation verification).
- **Isolated Patch Proposal & Validation**: Diff-bounded code-fix generation within `REMEDIATION_ALLOWED_PATHS`, validated by running `payment_api` tests inside a `tempfile.TemporaryDirectory()` with a minimal environment (no secrets).
- **Gated GitHub PR Remediation**: `GitHubAdapter` opens PRs only after `X-API-Key`-protected approval (or `AUTO_CREATE_PR=true`), with SHA-256 `diff_hash` TOCTOU verification and `REMEDIATION_AUTO_MERGE=false` by default.
- **Post-Remediation Verification & Postmortems**: Before/after baseline comparison with flapping protection, plus `PostmortemService` generating Markdown strictly from stored DB records.
- **Next.js Dashboard**: Incident list, detail timeline, evidence viewer, AI reasoning & citations, diff viewer with server-side Approve action, verification metrics, and postmortem tab.

### Planned
- Multi-worker distributed poller locking.
- Automatic PR merge detection and automated post-merge verification trigger.
- Slack-compatible incident/PR notifications.

---

## Technology Stack

- **Frontend**: Next.js `15.5.29`, React `19`, TypeScript `5.7`
- **Backend**: Python `3.11+`, FastAPI, Pydantic v2, `pydantic-settings`, `httpx`
- **Database**: Neon PostgreSQL (production), SQLite (isolated tests), SQLAlchemy `2.x` (`psycopg[binary]` v3), Alembic (`0001`–`0009`)
- **AI / ML**: Google Gemini (`google-genai` SDK, `gemini-4-hydrogen`)
- **Integrations**: GitHub REST API v3, Prometheus text exposition format
- **Testing**: Pytest, FastAPI `TestClient`, ESLint (`next lint`)

---

## System Architecture

```mermaid
flowchart LR
    P["Synthetic Payment API (:8001)"] -->|"/metrics & /admin/logs"| TP["TelemetryPoller & LogIngestion"]
    TP -->|"Interval Deltas"| DS["DetectionService"]
    DS -->|"Persist"| DB[("Neon PostgreSQL")]
    DS -->|"Trigger"| GI["Gemini / ToolInvestigator"]
    GI -->|"Propose Diff"| RS["RemediationService"]
    RS -->|"Isolated Temp Dir"| PV["PatchValidationService"]
    PV -->|"Approved + Hash Verified"| GH["GitHubAdapter (PR)"]
    FE["Next.js Dashboard (:3000)"] -->|"Server-Side X-API-Key"| BE["OpsPilot Backend (:8000)"]
    BE --> DB
```

---

## Project Structure

```text
OpsPilot-AI/
├── README.md
├── docs/
│   ├── LIVE_RUN_REPORT.md         # Live preflight & infrastructure observations
│   └── SECURITY_AUDIT.md          # Threat model & security findings
├── eval_results/                  # Evaluation JSON/Markdown outputs (gitignored)
├── backend/
│   ├── alembic.ini
│   ├── requirements.txt
│   ├── .env.example
│   ├── migrations/versions/       # Alembic migrations 0001–0009
│   ├── scripts/
│   │   ├── preflight.py           # Live infrastructure preflight checks
│   │   └── run_eval.py            # Evaluation harness (--model fake|live)
│   ├── app/
│   │   ├── main.py                # FastAPI app, CORS, lifespan, TelemetryPoller
│   │   ├── api/v1/                # health, incidents, remediations, webhooks, detection
│   │   ├── core/                  # config, logging, exceptions, security (redaction/delimiters)
│   │   ├── database/              # SQLAlchemy Base, engine, session management
│   │   ├── dependencies/          # get_db, verify_api_key (X-API-Key)
│   │   ├── models/                # Incident, Investigation, IncidentEvidence, RemediationProposal, Postmortem
│   │   ├── repositories/          # Data access layer
│   │   ├── schemas/               # Pydantic v2 schemas
│   │   └── services/              # Detection, Investigation, Remediation, Validation, Verification, Postmortem
│   └── tests/                     # 63 Pytest tests (incl. tests/security/test_adversarial.py)
├── services/
│   └── payment_api/               # Synthetic FastAPI service (:8001) + 4 Pytest tests
└── frontend/                      # Next.js 15 App Router dashboard (:3000)
```

---

## Prerequisites

- **OS**: Windows (PowerShell, no Docker required)
- **Python**: `3.11+`
- **Node.js**: `20+` (verified on `v24.18.0`)
- **External Accounts**: Neon PostgreSQL database, Google Gemini API key, GitHub PAT (for PR shipping)

---

## Installation & Setup (Windows PowerShell)

```powershell
# 1. Clone repository
git clone https://github.com/AdityaP116/OpsPilot-AI.git
cd OpsPilot-AI

# 2. Backend setup
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Edit backend\.env with DATABASE_URL, SECRET_KEY, API_KEY, GEMINI_API_KEY, etc.

# 3. Run Alembic migrations
.\.venv\Scripts\python.exe -m alembic upgrade head

# 4. Frontend setup
cd ..\frontend
Copy-Item .env.example .env.local
# Edit frontend\.env.local with API_BASE_URL=http://127.0.0.1:8000 and matching API_KEY
npm install
```

### Running Locally

```powershell
# Terminal 1: Synthetic Payment API (enable admin endpoints for local demo)
cd services\payment_api
$env:ENABLE_ADMIN_ENDPOINTS="true"
..\..\backend\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8001

# Terminal 2: OpsPilot Backend (single worker required for TelemetryPoller)
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000

# Terminal 3: Next.js Dashboard
cd frontend
npm run dev
```

- **OpsPilot Swagger UI**: `http://127.0.0.1:8000/docs`
- **Payment API Swagger UI**: `http://127.0.0.1:8001/docs`
- **Frontend Dashboard**: `http://localhost:3000`

---

## Environment Variables

| Variable | Description | Required | Example |
| :--- | :--- | :--- | :--- |
| `APP_ENV` | Runtime environment (`development`, `staging`, `production`) | No | `development` |
| `DATABASE_URL` | Neon PostgreSQL connection string (`postgresql+psycopg://`) | Yes | `postgresql+psycopg://user:pass@host/db?sslmode=require` |
| `SECRET_KEY` | Application secret key | Yes | `<random-48-byte-urlsafe>` |
| `API_KEY` | Shared `X-API-Key` secret (fails closed outside `development`) | Prod | `<random-32-byte-urlsafe>` |
| `CORS_ORIGINS` | Comma-separated allowed CORS origins | No | `http://localhost:3000` |
| `GEMINI_API_KEY` | Google Gemini API key | Yes (AI) | `<gemini-api-key>` |
| `GEMINI_MODEL` | Gemini model identifier | No | `gemini-4-hydrogen` |
| `TELEMETRY_POLL_ENABLED` | Enable in-process `TelemetryPoller` | No | `false` |
| `TELEMETRY_TARGETS` | Comma-separated `service=url` targets | No | `payment-api=http://127.0.0.1:8001/metrics` |
| `TELEMETRY_FAILURE_THRESHOLD` | Consecutive failures before availability incident | No | `3` |
| `TELEMETRY_RECOVERY_THRESHOLD` | Consecutive successes before resolving availability incident | No | `2` |
| `REMEDIATION_ALLOWED_PATHS` | Allowlisted repo path prefixes for patches | No | `services/payment_api/app,backend/app` |
| `REMEDIATION_MAX_DIFF_CHARS` | Maximum unified diff size in characters | No | `8000` |
| `REMEDIATION_AUTO_MERGE` | Auto-merge flag (defaults to `false`) | No | `false` |
| `AUTO_CREATE_PR` | Bypass manual `/approve` gate if `true` | No | `false` |
| `GITHUB_TOKEN` | GitHub PAT for opening PRs | PRs | `<github-pat>` |
| `GITHUB_REPO` | Target GitHub `owner/repo` | PRs | `owner/opspilot-test` |
| `ENABLE_ADMIN_ENDPOINTS` | Enables `/admin/*` on `payment_api` | Demo | `false` |
| `API_BASE_URL` | Backend URL used server-side by Next.js (`frontend/.env.local`) | Yes (FE) | `http://127.0.0.1:8000` |

---

## API Documentation

Interactive OpenAPI/Swagger documentation is available at `http://127.0.0.1:8000/docs`.

| Method | Endpoint | Description | Auth |
| :--- | :--- | :--- | :--- |
| `GET` | `/health` | Application liveness check | Public |
| `GET` | `/api/v1/health` | Database connectivity check (`503` if down) | Public |
| `GET` | `/api/v1/incidents` | List incidents with pagination & filters | `X-API-Key` |
| `POST` | `/api/v1/incidents` | Create an incident | `X-API-Key` |
| `GET` | `/api/v1/incidents/{id}` | Retrieve incident details | `X-API-Key` |
| `PATCH` | `/api/v1/incidents/{id}` | Update permitted fields & status | `X-API-Key` |
| `GET` | `/api/v1/incidents/{id}/evidence` | List persisted telemetry/log evidence | `X-API-Key` |
| `POST` | `/api/v1/incidents/{id}/investigate` | Run structured Gemini investigation | `X-API-Key` |
| `POST` | `/api/v1/incidents/{id}/investigate-tools` | Run bounded tool-calling investigator | `X-API-Key` |
| `POST` | `/api/v1/incidents/{id}/ingest-logs` | Pull bounded logs into `IncidentEvidence` | `X-API-Key` |
| `POST` | `/api/v1/incidents/{id}/remediate` | Propose allowlisted code-fix diff | `X-API-Key` |
| `POST` | `/api/v1/remediations/{id}/validate` | Validate patch in isolated temp copy | `X-API-Key` |
| `POST` | `/api/v1/remediations/{id}/approve` | Approve validated patch for shipping | `X-API-Key` |
| `POST` | `/api/v1/remediations/{id}/ship` | Open GitHub PR (idempotent) | `X-API-Key` |
| `POST` | `/api/v1/remediations/{id}/mark-applied` | Signal fix applied (`VERIFYING`) | `X-API-Key` |
| `POST` | `/api/v1/incidents/{id}/verify` | Verify post-fix recovery | `X-API-Key` |
| `GET` | `/api/v1/incidents/{id}/postmortem` | Get or generate postmortem Markdown | `X-API-Key` |
| `POST` | `/api/v1/webhooks/incidents` | Ingest external alert webhook | `X-API-Key` |
| `POST` | `/api/v1/detection/evaluate` | Evaluate rolling-window telemetry | `X-API-Key` |

---

## Database Design

```mermaid
erDiagram
    INCIDENTS ||--o{ INVESTIGATIONS : has
    INCIDENTS ||--o{ INCIDENT_EVIDENCE : has
    INCIDENTS ||--o{ REMEDIATION_PROPOSALS : has
    INCIDENTS ||--o| POSTMORTEMS : has
    INVESTIGATIONS ||--o{ REMEDIATION_PROPOSALS : informs
```

- **Migrations**: Managed by Alembic (`0001`–`0009`).
- **Concurrency Constraint**: Partial unique index `uq_open_incident_per_service_source` on `(service_name, source)` for open statuses (`DETECTED`, `INVESTIGATING`, `DIAGNOSED`, `REMEDIATING`, `VERIFYING`).

---

## Testing & Evaluation

```powershell
# Backend (63 tests — isolated SQLite + mocked external services)
cd backend
.\.venv\Scripts\python.exe -m pytest -q

# Synthetic Payment API (4 tests)
cd services\payment_api
..\..\backend\.venv\Scripts\python.exe -m pytest -q

# Frontend build & lint
cd frontend
npm run build
npm run lint

# Evaluation harness
cd backend
.\.venv\Scripts\python.exe -m scripts.run_eval --model fake --runs 1 --verify
```

> **Live Evaluation Results**: *Pending — paste real `--model live` results here after running with `GEMINI_API_KEY`.*

---

## Security Considerations & Known Limitations

- **Controls**: `X-API-Key` (`secrets.compare_digest`, fails closed outside `development`), secret redaction (`redact_secrets`), delimiter escaping (`sanitize_untrusted`), SSRF validation on `ingest-logs`, `diff_hash` TOCTOU verification, minimal-env `tempfile.TemporaryDirectory()` validation, `ENABLE_ADMIN_ENDPOINTS=false`, `REMEDIATION_AUTO_MERGE=false`, and Next.js security headers.
- **Known Limitations**:
  - `TelemetryPoller` runs in-process and requires a single backend worker (`--workers 1`).
  - `scan_diff_for_dangerous_code()` is denylist-based and can be bypassed by obfuscated imports.
  - On Windows without OS-level sandboxing, patched code in `tempfile.TemporaryDirectory()` can still read local files accessible to the user account.

---

## Security Note

The OpsPilot AI dashboard has no user login; whoever can reach it can approve fixes, so it is intended for local/demo use only.

## Sponsor Integrations

| Integration | Status | Notes |
|---|---|---|
| **Past incidents** (`find_similar_incidents`) | `MOCK ONLY` / `NOT VERIFIED LIVE` | Read-only investigator tool matching verified-resolved incidents by service, applied `target_file`, `failure_category`, or >=2 distinctive keywords. Repeat-fault test uses a scripted fake model (`MOCK ONLY`). |
| **n8n** | `MOCK ONLY` | Non-blocking webhook notifier (`NOTIFY_WEBHOOK_URL`, optional `NOTIFY_WEBHOOK_SECRET` HMAC-SHA256 + `X-OpsPilot-Timestamp`) for `incident_opened`, `pr_ready`, `verified_resolved`, and `verification_failed`. Example workflow in [`docs/n8n-workflow.json`](docs/n8n-workflow.json) is `NOT VERIFIED` until imported into n8n and **does not verify `X-OpsPilot-Signature` / `X-OpsPilot-Timestamp`**. Limitations: in-memory deduplication resets on restart, and daemon-thread notifications can be lost at shutdown. |
| **Keploy** | `Not implemented` | Deferred. |
| **Olostep** | `Not implemented` | Deferred. |

## License

No license has been specified for this repository.
