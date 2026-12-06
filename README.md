# OpsPilot AI

Autonomous AI SRE & on-call incident response platform: **Watch → Detect → Investigate → Identify Root Cause → Propose Fix → Human Approval → Verify Recovery**.

[![CI](https://github.com/AdityaP116/OpsPilot-AI/actions/workflows/ci.yml/badge.svg)](https://github.com/AdityaP116/OpsPilot-AI/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11+-blue)
![FastAPI](https://img.shields.io/badge/fastapi-0.115+-009688)
![Next.js](https://img.shields.io/badge/next.js-15-black)

- **Frontend (Vercel):** `https://ops-pilot-a.vercel.app`
- **Backend (Render):** `https://opspilot-ai-yili.onrender.com`

---

## Table of Contents

- [Architecture & Data Flow](#architecture--data-flow)
- [Implemented Capabilities](#implemented-capabilities)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [Getting Started (Local)](#getting-started-local)
- [Deployment (Vercel + Render + Docker)](#deployment-vercel--render--docker)
- [Environment Variables](#environment-variables)
- [Testing & Verification](#testing--verification)
- [Security Architecture](#security-architecture)
- [Sponsor Integrations](#sponsor-integrations)

---

## Architecture & Data Flow

```text
  [Payment API :8001] <---(poll /metrics)--- [TelemetryPoller]
                                                    |
                                            (threshold breach /
                                             availability failure)
                                                    v
  [Next.js UI :3000] <---(server-side API)--- [FastAPI Backend :8000]
         |                                          |
   (POST /api/remediations/[id]/approve)            +--> [ToolInvestigatorService (Gemini)]
   (POST /api/demo/[action])                        +--> [RemediationService -> GitHub PR]
         |                                          +--> [VerificationService]
         +---(Origin + JSON + X-API-Key)----------->+--> [n8n Webhook Notifier (async)]
```

1. **Watch & Detect:** `TelemetryPoller` scrapes `TELEMETRY_TARGETS` or `DetectionService.evaluate()` ingests telemetry samples, opening deduplicated `Incident` rows (enforced by a partial unique index on `(service_name, source)` for open incidents).
2. **Investigate & Diagnose:** `ToolInvestigatorService` runs a bounded read-only tool-calling loop (`query_incident_evidence`, `query_metrics`, `search_logs`, `read_repo_file`, `get_recent_commits`, `find_similar_incidents`) and verifies every `cited_evidence` item verbatim against tool outputs.
3. **Remediate & Human Approval:** `RemediationService` generates and validates a unified diff. `POST /api/remediations/[id]/approve` (Next.js route handler) enforces `Origin` and `application/json`, forwards `X-API-Key` server-side, and triggers GitHub PR creation.
4. **Verify & Notify:** `VerificationService` evaluates post-fix telemetry windows (`verified_resolved` / `verification_failed`). `notifier.py` dispatches non-blocking, HMAC-SHA256 signed webhooks to `NOTIFY_WEBHOOK_URL` after DB commit.

---

## Implemented Capabilities

- **Operations Overview (`/`):** Backend health indicator, active/resolved/total incident KPIs, service status cards, and recent incidents with 5s live refresh.
- **Incident Management (`/incidents` & `/incidents/[id]`):** Searchable, filterable, sortable, keyboard-navigable incident table; 6-stage vertical lifecycle timeline (`Detected`, `Investigated`, `Fix proposed`, `PR opened`, `Applied`, `Verified`); AI root cause & verified citations; monospace `+`/`-` diff viewer; focus-trapped approval dialog; Recharts before/after error-rate & latency chart; safe pure-React postmortem markdown renderer.
- **Interactive Demo Center (`/demo`):** Controlled `http_500`, `high_latency`, and `combined` fault injection against `payment-api` with auto-expiration (`1–300s`), `APP_ENV=production` rejection, and live incident pipeline progress (`Automated-test verified`, `Live E2E: Blocked by upstream Gemini 503` — see [LIVE_RUN_REPORT.md](docs/LIVE_RUN_REPORT.md)).
- **Past-Incident Matching (`find_similar_incidents`):** Matches `RESOLVED` incidents for the same service with `verified_resolved` verification and `APPLIED` remediation, ranked by `target_file`, `failure_category`, or `>= 2` distinctive non-stopword keywords.
- **n8n Webhook Notifier:** Non-blocking post-commit notifications for `incident_opened`, `pr_ready`, `verified_resolved`, and `verification_failed` with bounded deduplication and `4096`-byte payload cap.

---

## Tech Stack

- **Backend:** Python 3.11+, FastAPI, SQLAlchemy, Alembic (`0009_create_postmortems`), Pydantic Settings, `httpx`, `google-genai`
- **Frontend:** Next.js 15 (App Router), React 19, TypeScript, Tailwind CSS, Lucide React, Recharts, TanStack Query, Framer Motion, Zod
- **Database:** SQLite (default local/test) or Neon PostgreSQL (`DATABASE_URL`)
- **Synthetic Target:** FastAPI payment service (`services/payment_api`)

---

## Project Structure

```text
OpsPilot-AI/
├── .github/
│   ├── workflows/ci.yml     # PR CI: backend, payment-api, frontend
│   └── dependabot.yml       # Weekly pip + npm updates
├── backend/
│   ├── app/
│   │   ├── api/v1/          # FastAPI routers (health, incidents, remediations, webhooks, detection, demo)
│   │   ├── core/            # config.py, security.py (redact_secrets, sanitize_untrusted)
│   │   ├── dependencies/    # Fail-closed X-API-Key auth
│   │   ├── models/          # Incident, IncidentEvidence, Investigation, RemediationProposal, Postmortem
│   │   └── services/        # Detection, TelemetryPoller, ToolInvestigator, Remediation, Verification, Notifier
│   ├── alembic/             # Database migrations
│   ├── scripts/             # preflight.py, generate_traffic.py
│   ├── tests/               # Pytest suite (86 passed, SQLite, no network)
│   └── Dockerfile
├── frontend/
│   ├── public/logo.jpg      # App logo
│   ├── src/
│   │   ├── app/             # /, /incidents, /incidents/[id], /demo, /api/demo/[action], /api/remediations/[id]/approve
│   │   ├── components/      # AppShell, OverviewClient, IncidentListClient, IncidentDetailClient, VerificationChart, DemoControlsClient
│   │   └── lib/             # api.ts (server-only), utils.ts (cn)
│   ├── scripts/check-contrast.mjs
│   └── Dockerfile
├── services/payment_api/    # Synthetic target service (:8001)
└── docs/
    ├── LIVE_RUN_REPORT.md
    └── n8n-workflow.json    # Example n8n workflow export (NOT VERIFIED)
```

---

## Getting Started (Local)

```bash
# 1. Backend (:8000)
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env
alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# 2. Synthetic Payment API (:8001, new terminal)
cd services/payment_api
..\..\backend\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8001

# 3. Frontend (:3000, new terminal)
cd frontend
npm install
cp .env.example .env.local
npm run dev
```

---

## Deployment (Vercel + Render + Docker)

- **Vercel (Frontend):** Set **Root Directory** to `frontend`, configure `API_BASE_URL`, `API_KEY`, `DASHBOARD_BASE_URL`, and `ALLOWED_ORIGINS`, then deploy `main`.
- **Render (Backend):** Deploy `backend/` (or `backend/Dockerfile`) with `APP_ENV=production`, `API_KEY`, `DATABASE_URL`, `GEMINI_API_KEY`, `GITHUB_TOKEN`, `GITHUB_REPO`, `CORS_ORIGINS`, and `DASHBOARD_BASE_URL`. Keep `ENABLE_DEMO_CONTROLS=false` (automatically blocked in `production`).

---

## Environment Variables

**Backend (`backend/.env`):**

| Variable | Description | Required |
|---|---|---|
| `APP_ENV` | `development` or `production` (disables `/docs`, `/redoc`, `/openapi.json`, and `/api/v1/demo/*` in `production`) | No |
| `DATABASE_URL` | SQLAlchemy connection string (defaults to SQLite) | No |
| `API_KEY` | Required via `X-API-Key` on all protected routes when set | Recommended |
| `GEMINI_API_KEY` | Google Gemini API key | For AI investigation |
| `GITHUB_TOKEN` | GitHub PAT for PR creation | For PR creation |
| `GITHUB_REPO` | Target repo in `owner/repo` format | For PR creation |
| `TELEMETRY_TARGETS` | Comma-separated `service=http://host:port/metrics` | No |
| `NOTIFY_WEBHOOK_URL` | n8n webhook URL (`https://`, or `http://localhost` only) | No |
| `NOTIFY_WEBHOOK_SECRET` | HMAC-SHA256 secret for `X-OpsPilot-Signature` | No |
| `DASHBOARD_BASE_URL` | Base URL for `dashboard_url` in notifications | No |
| `ENABLE_DEMO_CONTROLS` | Enable `/api/v1/demo/*` (never in `production`) | No (default `false`) |

**Frontend (`frontend/.env.local`):**

| Variable | Description | Required |
|---|---|---|
| `API_BASE_URL` | Backend URL (`http://127.0.0.1:8000` or Render URL) | Yes |
| `API_KEY` | Server-side API key matching backend `API_KEY` | If backend `API_KEY` is set |
| `DASHBOARD_BASE_URL` | Frontend URL (`http://localhost:3000` or Vercel URL) | Yes |
| `ALLOWED_ORIGINS` | Comma-separated allowed `Origin` values for `POST` route handlers | Yes |

---

## Testing & Verification

```bash
# Backend unit & integration tests (86 passed, SQLite, no network)
cd backend; .\.venv\Scripts\python.exe -m pytest -q

# Synthetic Payment API tests (4 passed)
cd services/payment_api; ..\..\backend\.venv\Scripts\python.exe -m pytest -q

# Frontend lint, production build, and WCAG contrast check (26/26 passed)
cd frontend; npm run lint; npm run build; node scripts/check-contrast.mjs
```

---

## Security Architecture

- **Fail-Closed API Auth:** When `API_KEY` is set, all non-allowlisted backend routes require `X-API-Key` regardless of `APP_ENV`.
- **Server-Side Key Isolation:** `frontend/src/lib/api.ts` imports `"server-only"`; `X-API-Key` is never exposed to browser code (`NEXT_PUBLIC_` is unused).
- **CSRF / Origin Hardening:** `POST /api/remediations/[id]/approve` and `POST /api/demo/[action]` enforce `Origin` against `DASHBOARD_BASE_URL` + `ALLOWED_ORIGINS` and require `Content-Type: application/json`.
- **Dashboard Access:** The OpsPilot AI dashboard has no user login; whoever can reach it can approve fixes, so it is intended for local/demo use only.
- **Untrusted Content:** Logs, diffs, evidence, and postmortems are rendered as plain text / structured React nodes (no `dangerouslySetInnerHTML`, `javascript:` URLs blocked).

---

## Sponsor Integrations

| Integration | Status | Notes |
|---|---|---|
| **Past incidents** (`find_similar_incidents`) | `MOCK ONLY` / `NOT VERIFIED LIVE` | Read-only investigator tool matching verified-resolved incidents by service, applied `target_file`, `failure_category`, or `>= 2` distinctive keywords. |
| **n8n** | `MOCK ONLY` | Non-blocking webhook notifier (`NOTIFY_WEBHOOK_URL`, optional `NOTIFY_WEBHOOK_SECRET` HMAC-SHA256 + `X-OpsPilot-Timestamp`). [`docs/n8n-workflow.json`](docs/n8n-workflow.json) is `NOT VERIFIED` and does not verify `X-OpsPilot-Signature` / `X-OpsPilot-Timestamp`. |
| **Keploy** | `Not implemented` | Deferred. |
| **Olostep** | `Not implemented` | Deferred. |
