<div align="center">
  <img src="frontend/public/logo.jpg" alt="OpsPilot AI Logo" width="140" />
  <h1>OpsPilot AI</h1>
  <p><strong>Autonomous AI SRE &amp; On-Call Incident Response Platform</strong></p>
  <p>Watch &rarr; Detect &rarr; Investigate &rarr; Identify Root Cause &rarr; Propose Fix &rarr; Human Approval &rarr; Verify Recovery</p>

  <p>
    <a href="https://github.com/AdityaP116/OpsPilot-AI/actions/workflows/ci.yml"><img src="https://github.com/AdityaP116/OpsPilot-AI/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
    <img src="https://img.shields.io/badge/python-3.11+-blue" alt="Python 3.11+" />
    <img src="https://img.shields.io/badge/fastapi-0.115+-009688" alt="FastAPI" />
    <img src="https://img.shields.io/badge/next.js-15-black" alt="Next.js 15" />
    <img src="https://img.shields.io/badge/react-19-61dafb" alt="React 19" />
  </p>

  <p>
    <a href="https://ops-pilot-a.vercel.app"><strong>Live Frontend (Vercel)</strong></a>
    &nbsp;&bull;&nbsp;
    <a href="https://opspilot-ai-kk5g.onrender.com/health"><strong>Backend API (Render)</strong></a>
    &nbsp;&bull;&nbsp;
    <a href="docs/LIVE_RUN_REPORT.md"><strong>Live Run Report</strong></a>
  </p>
</div>

---

## Overview

**OpsPilot AI** is an autonomous on-call engineering console that watches service telemetry, opens deduplicated incidents on degradation, investigates root causes using bounded read-only tools with strict citation verification, proposes validated code patches, opens GitHub pull requests **only after explicit human approval**, and verifies post-fix recovery.

---

## Architecture

```mermaid
flowchart LR
    P["Payment API (:8001)"] -->|"/metrics"| TP["TelemetryPoller"]
    TP -->|"Threshold / Availability"| BE["FastAPI Backend (:8000)"]
    UI["Next.js Console (:3000)"] <-->|"Server-side X-API-Key"| BE
    BE -->|"Bounded Tools"| AI["ToolInvestigator (Gemini)"]
    BE -->|"Human-Approved PR"| GH["GitHub PR"]
    BE -->|"Post-Fix Metrics"| VER["VerificationService"]
    BE -->|"HMAC-SHA256"| N8N["n8n Webhook"]
```

---

## Key Capabilities

| Capability | Description | Verification |
|---|---|---|
| **Operations Overview (`/`)** | Backend health, active/resolved/total KPIs, service status cards, recent incidents (5s live refresh) | `Automated-test verified` |
| **Incident Management (`/incidents`, `/incidents/[id]`)** | Searchable/filterable/sortable table, 6-stage vertical timeline, evidence citations, `+`/`-` diff viewer, focus-trapped approval dialog | `Automated-test verified` |
| **AI Root-Cause Investigator** | Bounded Gemini tool-calling loop (`query_incident_evidence`, `query_metrics`, `search_logs`, `read_repo_file`, `get_recent_commits`, `find_similar_incidents`) with verbatim citation verification | `MOCK ONLY` (live blocked by Gemini 503) |
| **Verification & Postmortem** | Recharts before/after error-rate & latency chart (`VerificationChart`) + safe pure-React postmortem markdown renderer | `Automated-test verified` |
| **Interactive Demo Center (`/demo`)** | Controlled `http_500`, `high_latency`, and `combined` fault injection with auto-expiration (`1–300s`) and live pipeline progress | `Automated-test verified` |
| **n8n Webhook Notifier** | Non-blocking post-commit notifications (`incident_opened`, `pr_ready`, `verified_resolved`, `verification_failed`) with HMAC-SHA256 signing | `MOCK ONLY` (`docs/n8n-workflow.json` `NOT VERIFIED`) |

---

## Tech Stack

- **Frontend:** Next.js 15 (App Router), React 19, TypeScript, Tailwind CSS, Lucide React, Recharts, TanStack Query, Framer Motion, Zod
- **Backend:** Python 3.11+, FastAPI, SQLAlchemy, Alembic (`0009_create_postmortems`), Pydantic Settings, `httpx`, `google-genai`
- **Database:** SQLite (default local/test) or Neon PostgreSQL (`DATABASE_URL`)
- **Synthetic Target:** FastAPI Payment API (`services/payment_api`)
- **CI/CD & Tooling:** GitHub Actions (`.github/workflows/ci.yml`), Dependabot (`.github/dependabot.yml`), Docker (`backend/Dockerfile`, `frontend/Dockerfile`)

---

## Project Structure

```text
OpsPilot-AI/
├── .github/
│   ├── workflows/ci.yml         # PR CI: backend, payment-api, frontend
│   └── dependabot.yml           # Weekly pip + npm updates
├── backend/
│   ├── app/
│   │   ├── api/v1/              # FastAPI routers (health, incidents, remediations, webhooks, detection, demo)
│   │   ├── core/                # config.py, security.py (redact_secrets, sanitize_untrusted)
│   │   ├── dependencies/        # Fail-closed X-API-Key auth
│   │   ├── models/              # Incident, IncidentEvidence, Investigation, RemediationProposal, Postmortem
│   │   └── services/            # Detection, TelemetryPoller, ToolInvestigator, Remediation, Verification, Notifier
│   ├── alembic/                 # Database migrations
│   ├── scripts/                 # preflight.py, generate_traffic.py
│   ├── tests/                   # Pytest suite (86 passed, SQLite, no network)
│   └── Dockerfile
├── frontend/
│   ├── public/logo.jpg          # App logo
│   ├── src/
│   │   ├── app/                 # /, /incidents, /incidents/[id], /demo, /api/demo/[action], /api/remediations/[id]/approve
│   │   ├── components/          # AppShell, OverviewClient, IncidentListClient, IncidentDetailClient, VerificationChart, DemoControlsClient
│   │   └── lib/                 # api.ts (server-only), utils.ts (cn)
│   ├── scripts/check-contrast.mjs
│   └── Dockerfile
├── services/payment_api/        # Synthetic target service (:8001)
└── docs/
    ├── LIVE_RUN_REPORT.md
    └── n8n-workflow.json        # Example n8n workflow export (NOT VERIFIED)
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

Open `http://localhost:3000`.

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
| `API_BASE_URL` | Backend URL (`http://127.0.0.1:8000` or `https://opspilot-ai-kk5g.onrender.com`) | Yes |
| `API_KEY` | Server-side API key matching backend `API_KEY` | If backend `API_KEY` is set |
| `DASHBOARD_BASE_URL` | Frontend URL (`http://localhost:3000` or `https://ops-pilot-a.vercel.app`) | Yes |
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
