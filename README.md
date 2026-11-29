# OpsPilot AI

AI-powered autonomous on-call engineering platform designed to detect software incidents, investigate root causes, generate code fixes, run regression tests, and verify recovery.

## Current Implementation Status

**Phase 1A: Backend Foundation (Implemented)**
- Modular FastAPI backend (`backend/`)
- Health endpoints (`GET /health`, `GET /api/v1/health`)
- Neon PostgreSQL integration via SQLAlchemy 2.x + `psycopg` v3
- Alembic database migrations (`0001_create_incidents`)
- `Incident` ORM model, Pydantic v2 schemas, Repository, and Service layers
- Incident CRUD & status-transition APIs (`/api/v1/incidents`)
- Isolated Pytest suite (`tests/test_health.py`, `tests/test_incidents.py`)

*Future phases (not yet implemented): AI agents (Gemini), monitoring integrations, workflow automation, and Next.js frontend.*

## Quick Start (Windows PowerShell)

See [backend/README.md](backend/README.md) for full setup, Neon PostgreSQL configuration, Alembic migrations, and testing instructions.
