# OpsPilot AI

Autonomous on-call incident response console: watch telemetry, investigate root causes with bounded evidence citations, propose validated code fixes, and verify recovery after human approval.

![CI](https://github.com/AdityaP116/OpsPilot-AI/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/python-3.11+-blue)
![FastAPI](https://img.shields.io/badge/fastapi-0.115+-009688)
![Next.js](https://img.shields.io/badge/next.js-15-black)
![Status](https://img.shields.io/badge/status-in%20development-orange)

## Table of Contents

- [Architecture & Data Flow](#architecture--data-flow)
- [Implemented Capabilities](#implemented-capabilities)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [Getting Started](#getting-started)
- [Environment Variables](#environment-variables)
- [Testing & Verification](#testing--verification)
- [Security Architecture & Notes](#security-architecture--notes)
- [Sponsor Integrations](#sponsor-integrations)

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
         |                                          +--> [RemediationService -> GitHub PR]
         +---(Origin + JSON + X-API-Key)----------->+--> [VerificationService]
                                                    +--> [n8n Webhook Notifier (async)]
```

1. **Detection:** `TelemetryPoller` scrapes `TELEMETRY_TARGETS` or `DetectionService.evaluate()` ingests telemetry samples, opening deduplicated `Incident` rows (enforced by partial unique index on `(service_name, source)` for open incidents).
2. **Investigation:** `ToolInvestigatorService` runs a bounded read-only tool-calling loop (`query_incident_evidence`, `query_metrics`, `search_logs`, `read_repo_file`, `get_recent_commits`, `find_similar_incidents`) and verifies every `cited_evidence` item verbatim against tool outputs.
3. **Remediation & Human Approval:** `RemediationService` generates and validates a unified diff. `POST /api/remediations/[id]/approve` (Next.js route handler) enforces `Origin` and `application/json`, forwards `X-API-Key` server-side, and triggers GitHub PR creation.
4. **Verification & Notification:** `VerificationService` evaluates post-fix telemetry windows (`verified_resolved` / `verification_failed`). `notifier.py` dispatches non-blocking, HMAC-SHA256 signed webhooks to `NOTIFY_WEBHOOK_URL` after DB commit.

## Implemented Capabilities

- **Telemetry Polling & Detection:** Threshold-based 5xx/latency detection and consecutive availability failure tracking.
- **Bounded Tool-Calling Investigator:** Read-only tools with untrusted-data XML delimiters (`<untrusted_...>`), `redact_secrets()`, and strict citation verification.
- **Past-Incident Matching (`find_similar_incidents`):** Matches `RESOLVED` incidents for the same service with `verified_resolved` verification and `APPLIED` remediation, ranked by `target_file`, `failure_category`, or `>= 2` distinctive non-stopword keywords.
- **Next.js Incident Console:** Self-hosted `Atkinson Hyperlegible` + `JetBrains Mono` typography, light/muted-dark themes (`prefers-color-scheme` + cookie toggle), sortable/keyboard-navigable incident table, expandable lifecycle timeline, before/after SVG verification chart, and focus-trapped approval confirmation dialog.
- **Interactive Demo Controls (`/demo`):** Controlled `http_500`, `high_latency`, and `combined` fault injection against `payment-api` with auto-expiration (`1–300s`), `APP_ENV=production` rejection, and a live incident pipeline view (`Automated-test verified`, `Live E2E: Not verified`).
- **n8n Webhook Notifier:** Non-blocking post-commit notifications for `incident_opened`, `pr_ready`, `verified_resolved`, and `verification_failed` with bounded deduplication and payload size cap (`4096` bytes).

## Tech Stack

- **Backend:** Python 3.11+, FastAPI, SQLAlchemy, Alembic, Pydantic Settings, `httpx`, `google-genai`
- **Frontend:** Next.js 15 (App Router), React 19, TypeScript, `next/font/google`
- **Database:** SQLite (default local/test) or PostgreSQL (`DATABASE_URL`)
- **Synthetic Target:** FastAPI payment service (`services/payment_api`)

## Project Structure

```text
OpsPilot-AI/
├── backend/
│   ├── app/
│   │   ├── api/v1/          # FastAPI routers & fail-closed X-API-Key auth
│   │   ├── core/            # config.py, security.py (redact_secrets, sanitize_untrusted)
│   │   ├── models/          # Incident, IncidentEvidence, Investigation, RemediationProposal, Postmortem
│   │   └── services/        # Detection, TelemetryPoller, ToolInvestigator, Remediation, Verification, Notifier
│   ├── alembic/             # Database migrations
│   ├── scripts/preflight.py # Environment & connectivity preflight checks
│   └── tests/               # Pytest suite (SQLite, no network)
├── frontend/
│   ├── src/
│   │   ├── app/             # Next.js pages & server-side /api/remediations/[id]/approve proxy
│   │   ├── components/      # IncidentListClient, IncidentDetailClient, StatusMarkers, ThemeToggle
│   │   └── lib/api.ts       # server-only backend client
│   └── scripts/check-contrast.mjs # WCAG 2.1 contrast ratio checker
├── services/payment_api/    # Synthetic target service on :8001
└── docs/n8n-workflow.json   # Example n8n workflow export (NOT VERIFIED)
```

## Getting Started

### Prerequisites

- Python 3.11+
- Node.js 20+ and `npm`

### Setup & Run

```bash
# 1. Backend
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env
alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# 2. Synthetic Payment API (new terminal)
cd services/payment_api
..\..\backend\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8001

# 3. Frontend (new terminal)
cd frontend
npm install
cp .env.example .env.local
npm run dev
```

Open `http://localhost:3000`.

## Environment Variables

**Backend (`backend/.env`):**

| Variable | Description | Required |
|---|---|---|
| `DATABASE_URL` | SQLAlchemy connection string (defaults to SQLite) | No |
| `API_KEY` | Required via `X-API-Key` on protected routes in all `APP_ENV` modes when set | Recommended |
| `GEMINI_API_KEY` | Google Gemini API key | For AI investigation |
| `GITHUB_TOKEN` | GitHub PAT for PR creation | For PR creation |
| `GITHUB_REPO` | Target repo in `owner/repo` format | For PR creation |
| `TELEMETRY_TARGETS` | Comma-separated `service=http://host:port/metrics` | No |
| `NOTIFY_WEBHOOK_URL` | n8n webhook URL (`https://`, or `http://localhost` only) | No |
| `NOTIFY_WEBHOOK_SECRET` | HMAC-SHA256 secret for `X-OpsPilot-Signature` | No |
| `DASHBOARD_BASE_URL` | Base URL for `dashboard_url` in notifications | No |
| `ENABLE_DEMO_CONTROLS` | Enable `/api/v1/demo/*` fault-injection controls (never in production) | No (default `false`) |

**Frontend (`frontend/.env.local`):**

| Variable | Description | Required |
|---|---|---|
| `API_BASE_URL` | Backend URL (default `http://127.0.0.1:8000`) | No |
| `API_KEY` | Server-side API key matching `backend/.env` | If backend `API_KEY` is set |
| `ALLOWED_ORIGINS` | Comma-separated allowed `Origin` values for `POST /api/remediations/[id]/approve` | No |
| `NEON_AUTH_BASE_URL` | Neon Managed Better Auth URL from Neon Console | Yes (for dashboard auth) |
| `NEON_AUTH_COOKIE_SECRET` | Cookie signing secret (>= 32 chars; required at `next build` time) | Yes (for dashboard auth) |
| `ALLOWED_USERS` | Comma-separated verified emails/usernames allowed to view dashboard & approve fixes | Yes (for dashboard auth) |

## Testing & Verification

```bash
# Backend unit & integration tests (84 passed, SQLite, no network)
cd backend; .\.venv\Scripts\python.exe -m pytest -q

# Synthetic Payment API tests (4 passed)
cd services/payment_api; ..\..\backend\.venv\Scripts\python.exe -m pytest -q

# Frontend production build, lint, and WCAG contrast check
cd frontend; npm run build; npm run lint; node scripts/check-contrast.mjs
```

## Security Architecture & Notes

- **Fail-Closed API Auth:** When `API_KEY` is set, all non-allowlisted backend routes require `X-API-Key` regardless of `APP_ENV`.
- **Server-Side Key Isolation:** `frontend/src/lib/api.ts` imports `"server-only"`; `X-API-Key` is never exposed to browser code.
- **Dashboard Access:** Protected by Neon Managed Better Auth (`@neondatabase/auth` `0.7.0-beta` — pre-1.0 beta package, `middleware.ts`, `/sign-in`, `/api/auth/[...path]`) plus `ALLOWED_USERS` allowlist on every server-side fetch, server page, `/api/demo/[action]`, and `/api/remediations/[id]/approve` (`NOT VERIFIED` live against a real Neon Console URL). Auth state lives in Postgres `neon_auth` schema and is not managed or dropped by Alembic.
  - **Pre-deployment requirement:** Upgrade to **Next.js 16** (which also moves `middleware.ts` to `proxy.ts`) together with a `@neondatabase/auth` release depending on `better-auth >= 1.7.7`, and in the **Neon Console Auth settings** confirm **Magic Link and social/OAuth providers are disabled** before public deployment.
  - **Open `npm audit` items (7 total: 1 critical, 4 high, 1 moderate, 1 low):**
    - `better-auth` (`GHSA-965c-763c-88jm`, critical, fixed in `better-auth 1.7.7`): this app does not host a `better-auth` server and uses email/password only, so the vulnerable path is not reachable through the frontend dependency; the Neon-hosted service's patch level and its Magic Link / social-provider configuration are `NOT VERIFIED`.
    - `@better-auth/drizzle-adapter` (`GHSA-44jh-23m7-hpcf`, transitive via `@neondatabase/auth`), `postcss` (`GHSA-qx2v-qp2m-jg93`, `GHSA-6g55-p6wh-862q`, `GHSA-fxqj-rqcc-2cmp`, `GHSA-r28c-9q8g-f849`; transitive via `next@15.5.29`), and `zod` (`GHSA-mrhx-c7xc-m3w5`; transitive via `@neondatabase/auth`).
  - **Post-deploy smoke test:** (1) Unauthenticated `GET /` redirects to `/sign-in` and `POST /api/remediations/<id>/approve` returns `401`. (2) Logged-in user not in `ALLOWED_USERS` receives `403`.
  - **Limitation:** The dashboard login path has not been tested end to end with the real session cookie until the frontend env variables are set (`NOT VERIFIED`).
- **Untrusted Content:** Logs, diffs, evidence, and postmortems are rendered as plain text / structured React nodes (no `dangerouslySetInnerHTML`, `javascript:` URLs blocked).

## Sponsor Integrations

| Integration | Status | Notes |
|---|---|---|
| **Past incidents** (`find_similar_incidents`) | `MOCK ONLY` / `NOT VERIFIED LIVE` | Read-only investigator tool matching verified-resolved incidents by service, applied `target_file`, `failure_category`, or `>= 2` distinctive keywords. Repeat-fault test uses a scripted fake model (`MOCK ONLY`). |
| **n8n** | `MOCK ONLY` | Non-blocking webhook notifier (`NOTIFY_WEBHOOK_URL`, optional `NOTIFY_WEBHOOK_SECRET` HMAC-SHA256 + `X-OpsPilot-Timestamp`). Example workflow in [`docs/n8n-workflow.json`](docs/n8n-workflow.json) is `NOT VERIFIED` until imported into n8n and **does not verify `X-OpsPilot-Signature` / `X-OpsPilot-Timestamp`**. Limitations: in-memory deduplication resets on restart, and daemon-thread notifications can be lost at shutdown. |
| **Keploy** | `Not implemented` | Deferred. |
| **Olostep** | `Not implemented` | Deferred. |
