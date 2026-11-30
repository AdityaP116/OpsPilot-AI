# OpsPilot AI — Backend (Phase 1A)

## Technology Stack

- **Python**: 3.11+
- **Framework**: FastAPI
- **Database**: Neon PostgreSQL
- **ORM**: SQLAlchemy 2.x (`psycopg` v3 driver)
- **Migrations**: Alembic
- **Validation**: Pydantic v2 & `pydantic-settings`
- **Testing**: Pytest + FastAPI `TestClient`

## Architecture Overview

```text
backend/
├── alembic.ini
├── requirements.txt
├── .env.example
├── migrations/
│   ├── env.py
│   └── versions/
├── app/
│   ├── main.py              # FastAPI app, CORS, lifespan, /health
│   ├── api/v1/              # Versioned API routers (health, incidents)
│   ├── core/                # Config, structured logging, exception handlers
│   ├── database/            # SQLAlchemy Base, engine, session management
│   ├── dependencies/        # FastAPI dependency injection (get_db)
│   ├── models/              # SQLAlchemy ORM models (Incident)
│   ├── repositories/        # Data access layer
│   ├── schemas/             # Pydantic v2 request/response schemas
│   └── services/            # Business logic & state transition validation
└── tests/                   # Isolated Pytest suite
```

## Prerequisites (Windows, No Docker)

- Python 3.11+ installed and on `PATH`
- A Neon PostgreSQL database project

## Installation & Setup (PowerShell)

Run all commands from the `backend` directory:

```powershell
cd backend

# 1. Create virtual environment
python -m venv .venv

# 2. Activate virtual environment
.\.venv\Scripts\Activate.ps1

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure environment variables
Copy-Item .env.example .env
```

Edit `backend\.env` and set:
- `DATABASE_URL`: Your Neon PostgreSQL connection string using `postgresql+psycopg://` and `sslmode=require`, for example:
  `postgresql+psycopg://<user>:<password>@<ep-host>.neon.tech/<dbname>?sslmode=require`
- `SECRET_KEY`: A strong random string.

## Database Migrations (Alembic)

Apply the initial migration to your Neon database:

```powershell
alembic upgrade head
```

To generate a new migration after future model changes:

```powershell
alembic revision --autogenerate -m "describe_change"
```

## Running Locally

```powershell
python -m uvicorn app.main:app --reload
```

- Swagger UI: `http://127.0.0.1:8000/docs`
- ReDoc: `http://127.0.0.1:8000/redoc`

## API Endpoints

- `GET /health` — Application liveness check
- `GET /api/v1/health` — Database connectivity check (returns `503` if DB is unavailable)
- `POST /api/v1/incidents` — Create an incident
- `GET /api/v1/incidents` — List incidents (supports `skip`, `limit`, `severity`, `status`, `service_name`)
- `GET /api/v1/incidents/{incident_id}` — Retrieve an incident by UUID
- `PATCH /api/v1/incidents/{incident_id}` — Update permitted fields and validate status transitions

## Running Tests

Tests run against an isolated in-memory SQLite database and never touch production Neon data:

```powershell
pytest -v
```

## Windows-Specific Notes

- If PowerShell blocks `Activate.ps1` with an execution policy error, run:
  `Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser`
- Use `python -m uvicorn ...` and `python -m pytest` if scripts in `.venv\Scripts` are not resolved directly.

## Telemetry & Detection Architecture

- **Request-level detection (`source="detection-engine"`)**: Evaluates interval deltas of HTTP requests (`http_requests_total`, `http_requests_by_status_total`, `http_request_latency_sum_ms`) against error-rate and latency thresholds. Interval average latency is computed strictly as `(current_latency_sum - prev_latency_sum) / delta_requests`.
- **Target availability detection (`source="availability-monitor"`)**: Tracks consecutive scrape failures (`TIMEOUT`, `UNREACHABLE`, `INVALID_METRICS`). Creates an availability incident after `TELEMETRY_FAILURE_THRESHOLD` consecutive failures and resolves it only after `TELEMETRY_RECOVERY_THRESHOLD` consecutive successful scrapes. Zero-traffic scrapes count as successful availability checks without fabricating request telemetry.
- **Single-instance limitation**: `TelemetryPoller` runs in-process inside FastAPI's `lifespan` and is intended for a single backend instance.
- **PostgreSQL verification status**: Unit and migration tests run on isolated SQLite; live Neon PostgreSQL verification requires network/DNS access and `alembic upgrade head`.

## Known Limitations

- AI root-cause investigation, code-fix generation, and monitoring webhooks are not implemented in Phase 1A.
- `alembic upgrade head` requires a valid `DATABASE_URL` in `backend\.env`.
