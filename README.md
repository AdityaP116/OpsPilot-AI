# OpsPilot AI

AI-powered incident monitoring, deterministic detection, and root-cause investigation platform built with FastAPI, SQLAlchemy 2.x, Alembic, and Google Gemini.

---

## Current Implementation Status

| Phase               | Scope                                                                                                                                  | Status                                         |
| :------------------ | :------------------------------------------------------------------------------------------------------------------------------------- | :--------------------------------------------- |
| **Phase 1A**        | FastAPI backend foundation, `Incident` model, CRUD & state machine, Alembic, health checks                                             | Implemented & Unit-Tested                      |
| **Phase 1B**        | Webhook ingestion (`POST /api/v1/webhooks/incidents`), `Investigation` model, `GeminiInvestigationService`                             | Implemented & Unit-Tested (mocked Gemini)      |
| **Phase 2**         | Synthetic Payment API (`services/payment_api`), Prometheus `/metrics`, `DetectionService`, `IncidentEvidence`                          | Implemented & Unit-Tested                      |
| **Phase 2B.1**      | Direct recovery lifecycle, `(service_name, source)` partial unique index, `IncidentEvidenceRepository`                                 | Implemented & Unit-Tested                      |
| **Phase 2B.2–2B.4** | Async `TelemetryPoller`, `http_request_latency_sum_ms`, availability & recovery thresholds, `X-API-Key` auth, Gemini prompt delimiters | Implemented & Unit-Tested                      |
| **Phase 2B.6**      | Poller double-start guard, bounded shutdown, DB `connect_timeout=10`, `SQLAlchemyError` rollback resilience                            | Implemented & Unit-Tested                      |
| **Phase 3A**        | Code-fix generation & `RemediationProposal` (`POST /api/v1/incidents/{id}/remediate`), path allowlist, diff limit                      | Implemented & Unit-Tested (mocked Gemini)      |
| **Phase 3B**        | GitHub PR remediation (`GitHubAdapter`, `POST /api/v1/remediations/{id}/ship`, `REMEDIATION_AUTO_MERGE=false`)                         | Implemented & Unit-Tested (fake-backed GitHub) |
| **Phase 3C**        | Regression verification (`VerificationService`, `POST /api/v1/incidents/{id}/verify`)                                                  | Implemented & Unit-Tested                      |
| **Phase 3F**        | Postmortem generation (`PostmortemService`, `GET /api/v1/incidents/{id}/postmortem`)                                                   | Implemented & Unit-Tested                      |
| **Phase 3G**        | Next.js dashboard (`frontend/`, incident list, detail, evidence, AI reasoning, remediation approve, postmortem)                        | Implemented                                    |

---

## Architecture Overview

```text
Synthetic Payment API (:8001)              OpsPilot AI Backend (:8000)
┌───────────────────────────┐              ┌────────────────────────────────────┐
│ POST /payments            │              │ TelemetryPoller (lifespan task)    │
│ GET  /payments/{id}       │              │   ├─ Availability & recovery track │
│ POST /admin/inject-fault  │◄── /metrics ─┤   └─ Interval delta & latency sum  │
│ POST /admin/reset         │              │               │                    │
└───────────────────────────┘              │               ▼                    │
                                           │ DetectionService.evaluate()        │
                                           │   ├─ Incident + IncidentEvidence   │
                                           │   └─ GeminiInvestigationService    │
                                           │        └─ Investigation (JSON)     │
                                           └────────────────────────────────────┘
```

### Repository Structure

```text
OpsPilot-AI/
├── README.md
├── backend/
│   ├── alembic.ini
│   ├── requirements.txt
│   ├── .env.example
│   ├── migrations/versions/       # Alembic migrations 0001–0005
│   ├── app/
│   │   ├── main.py                # FastAPI app, CORS, lifespan, TelemetryPoller
│   │   ├── api/v1/                # health, incidents, webhooks, detection
│   │   ├── core/                  # pydantic-settings config, logging, exceptions
│   │   ├── database/              # SQLAlchemy 2.x engine, session, Base
│   │   ├── dependencies/          # get_db, verify_api_key (X-API-Key)
│   │   ├── models/                # Incident, Investigation, IncidentEvidence
│   │   ├── repositories/          # IncidentRepository, InvestigationRepository, IncidentEvidenceRepository
│   │   ├── schemas/               # Pydantic v2 request/response schemas
│   │   └── services/              # IncidentService, DetectionService, TelemetryPoller, GeminiInvestigationService
│   └── tests/                     # 30 isolated Pytest tests (SQLite + mocked HTTP/Gemini)
└── services/
    └── payment_api/               # Independent synthetic FastAPI service + 3 Pytest tests
```

---

## Quick Start (Windows PowerShell, No Docker)

### 1. Backend Setup

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Configure `backend\.env`:

- `DATABASE_URL`: Neon PostgreSQL URL (`postgresql+psycopg://...?sslmode=require`)
- `SECRET_KEY`: Random secret (`python -c "import secrets; print(secrets.token_urlsafe(48))"`)
- `GEMINI_API_KEY`: Google Gemini API key (for live `/investigate` calls)
- `API_KEY`: Optional shared secret for `X-API-Key` on `/api/v1/webhooks/*` and `/api/v1/detection/*`
- `TELEMETRY_POLL_ENABLED=true` and `TELEMETRY_TARGETS=payment-api=http://127.0.0.1:8001/metrics`

### 2. Database Migrations

```powershell
cd backend
.\.venv\Scripts\python.exe -m alembic upgrade head
```

### 3. Run Services Locally

```powershell
# Terminal 1: Synthetic Payment API
cd services\payment_api
..\..\backend\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8001

# Terminal 2: OpsPilot AI Backend (single worker required for in-process TelemetryPoller)
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000

# Terminal 3: Next.js Frontend Dashboard
cd frontend
Copy-Item .env.example .env.local
npm install
npm run dev
```

- **OpsPilot Swagger UI**: `http://127.0.0.1:8000/docs`
- **Payment API Swagger UI**: `http://127.0.0.1:8001/docs`

---

## Running Tests

```powershell
# OpsPilot Backend (30 tests — isolated SQLite & mocked external services)
cd backend
.\.venv\Scripts\python.exe -m pytest -v

# Synthetic Payment API (3 tests)
cd services\payment_api
..\..\backend\.venv\Scripts\python.exe -m pytest -v
```

---

## Evaluation

Run the evaluation harness across the 4 catalog faults:

```powershell
cd backend
# Fake mode (offline, for CI/tests)
.\.venv\Scripts\python.exe -m scripts.run_eval --model fake --runs 1 --verify

# Live mode (requires GEMINI_API_KEY in backend/.env)
.\.venv\Scripts\python.exe -m scripts.run_eval --model live --runs 3 --verify
```

Results are saved to `eval_results/` (gitignored).

> **Live Evaluation Results**: *Pending — paste real `--model live` results here after running with `GEMINI_API_KEY`.*

## Security

- **Threat Model**: Untrusted telemetry/logs → LLM → code patch → isolated test execution → GitHub PR.
- **Controls**:
  - `X-API-Key` (`verify_api_key` with `secrets.compare_digest`, fails closed outside `development`).
  - Secret redaction (`redact_secrets`) and delimiter escaping (`sanitize_untrusted`) before DB evidence storage and LLM prompts.
  - Path allowlist (`REMEDIATION_ALLOWED_PATHS`), diff size limit (`REMEDIATION_MAX_DIFF_CHARS`), `diff_hash` TOCTOU verification, and minimal-env `tempfile.TemporaryDirectory()` validation.
  - Safe defaults: `REMEDIATION_AUTO_MERGE=false`, `AUTO_CREATE_PR=false`, `ENABLE_ADMIN_ENDPOINTS=false`.
  - Next.js security headers (`X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `CSP`).
- **Known Security Limitations**:
  - `scan_diff_for_dangerous_code()` is denylist-based and can be bypassed by obfuscated imports.
  - On Windows without OS-level sandboxing, patched code in `tempfile.TemporaryDirectory()` can still read local files accessible to the user account.

## Known Limitations

- **Single-instance polling**: `TelemetryPoller` runs in-process inside FastAPI's `lifespan` and is intended for a single backend worker (`--workers 1`).
- **Live infrastructure verification**: Unit tests use isolated SQLite and mocked HTTP/Gemini; live Neon PostgreSQL migrations and live Gemini API calls require valid network/DNS access and credentials in `backend\.env`.
