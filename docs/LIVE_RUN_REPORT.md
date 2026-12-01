# OpsPilot AI — Live Run Report

**Date**: 2026-12-01

## Stage 4A — Preflight Results

| Check | Status | Details |
| :--- | :--- | :--- |
| `env_vars` | **FAIL** | `Missing: API_KEY` |
| `dns` | **VERIFIED LIVE (PASS)** | Resolved `ep-long-credit-begkxnu0-pooler.c-9.us-east-2.aws.neon.tech` |
| `db_alembic` | **VERIFIED LIVE (PASS)** | DB connected (`SELECT 1`); `alembic` at head (`0009_create_postmortems`) |
| `gemini` | **FAIL** | `Gemini failed (ClientError)` |
| `github` | **FAIL** | `Repo GET returned 404` |
| `services_health` | **FAIL** | `ConnectError` (`:8000` and `:8001` not running) |
| `api_key_auth` | **FAIL** | `ConnectError` (`:8000` not running) |

## Unverified Assumptions
- Live Gemini investigation (`ClientError` in preflight).
- Live GitHub PR creation (`404` on configured `GITHUB_REPO`).
- Live `payment_api` → `TelemetryPoller` → `DetectionService` → Neon E2E loop.
