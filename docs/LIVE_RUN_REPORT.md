# OpsPilot AI — Live Run Report

## Environment & Preflight
- **Preflight (`backend/scripts/preflight.py`):** `7/7 PASS` (`env_vars`, `dns`, `db_alembic` at `0009_create_postmortems`, `gemini` `gemini-4-hydrogen`, `github` `AdityaP116/payment-api-test`, `services_health` `:8001` & `:8000`, `api_key_auth` `401`).

## Stage A: Baseline Traffic (`VERIFIED LIVE`)
- `generate_traffic.py --rate 5 --duration 60` against `payment-api`:
  - `2xx=300 4xx=0 5xx=0 errors=0 p50_ms=6.59 p95_ms=10.19`
  - No incident opened.

## Stage B: Golden Path (`division_by_zero_fee`)
| Step | Status | Observed Result |
|---|---|---|
| 1. Fault Injection & Traffic | `VERIFIED LIVE` | `2xx=0 4xx=0 5xx=75 errors=0 p50_ms=8.39 p95_ms=10.39` |
| 2. Detection (`detection/evaluate`) | `VERIFIED LIVE` | Created `INC-C4941FD5` (`service=payment-api`, `status=INVESTIGATING`) |
| 3. `investigate-tools` (Live Gemini) | `BLOCKED` | Upstream Gemini returned `503 UNAVAILABLE` (high demand) / 90s timeout |
| 4. `remediate` / `validate` / `approve` / `ship` | `NOT VERIFIED` | Blocked by upstream Gemini `503` |
| 5. `verify` / `postmortem` | `NOT VERIFIED` | Blocked by upstream Gemini `503` |

## Stage C & D
- **Stage C (Repeat & Learn):** `NOT VERIFIED` live (covered by `MOCK ONLY` scripted-model tests in `backend/tests/test_similar_incidents.py`).
- **Stage D (Guardrails):** `Automated-test verified` in `backend/tests/` (`85 passed, 3 warnings`).
