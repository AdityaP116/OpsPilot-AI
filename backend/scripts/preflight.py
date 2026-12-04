"""Live infrastructure preflight checks for OpsPilot AI (never prints secrets)."""

import socket
import sys
from pathlib import Path
from urllib.parse import urlparse

import httpx
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from google import genai
from sqlalchemy import text

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings  # noqa: E402
from app.database.session import get_engine  # noqa: E402


def check_env_vars() -> tuple[bool, str]:
    """Verify required env vars are non-empty without printing values."""
    s = get_settings()
    required = {
        "DATABASE_URL": s.database_url,
        "GEMINI_API_KEY": s.gemini_api_key,
        "API_KEY": s.api_key,
        "GITHUB_TOKEN": s.github_token,
        "GITHUB_REPO": s.github_repo,
    }
    missing = [name for name, val in required.items() if not val]
    if missing:
        return False, f"Missing: {', '.join(missing)}"
    return True, "All required env vars present"


def check_dns() -> tuple[bool, str]:
    """Resolve DATABASE_URL hostname via socket.getaddrinfo."""
    s = get_settings()
    host = urlparse(s.database_url).hostname
    if not host:
        return False, "No hostname in DATABASE_URL"
    try:
        socket.getaddrinfo(host, 5432)
        return True, f"Resolved {host}"
    except Exception as exc:
        return False, f"DNS resolution failed ({type(exc).__name__})"


def check_db_and_alembic() -> tuple[bool, str]:
    """Run SELECT 1 and verify alembic current == head."""
    try:
        engine = get_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            rev = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
        cfg = Config(str(BACKEND_DIR / "alembic.ini"))
        cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
        head = ScriptDirectory.from_config(cfg).get_current_head()
        if rev != head:
            return False, f"Alembic revision {rev} != head {head}"
        return True, f"DB connected; alembic at head ({head})"
    except Exception as exc:
        return False, f"DB/Alembic check failed ({type(exc).__name__})"


def check_gemini() -> tuple[bool, str]:
    """Run up to 3 Gemini API attempts with backoff and report sanitized status."""
    import re
    import time
    from app.core.security import redact_secrets

    s = get_settings()
    if not s.gemini_api_key:
        return False, f"model={s.gemini_model}: GEMINI_API_KEY not set (0/3 attempts succeeded)"

    last_detail = ""
    for attempt in range(3):
        try:
            client = genai.Client(api_key=s.gemini_api_key)
            resp = client.models.generate_content(model=s.gemini_model, contents="Reply with OK.")
            if getattr(resp, "text", None):
                return True, f"model={s.gemini_model}: responded ({attempt + 1}/3 attempts, 1 succeeded)"
            last_detail = "Empty response from Gemini"
        except Exception as exc:
            status_code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
            raw_msg = getattr(exc, "message", None) or str(exc)
            sanitized = redact_secrets(re.sub(r"\?[^\s'\"]+", "", str(raw_msg)))[:200]
            status_str = f"HTTP {status_code}" if status_code is not None else type(exc).__name__
            last_detail = f"{status_str}: {sanitized}"
        if attempt < 2:
            time.sleep(0.5 * (2 ** attempt))

    return False, f"model={s.gemini_model}: {last_detail} (0/3 attempts succeeded)"


def check_github() -> tuple[bool, str]:
    """Verify GitHub repo, base branch, and services/payment_api/ directory."""
    s = get_settings()
    if not s.github_token or not s.github_repo:
        return False, "GITHUB_TOKEN or GITHUB_REPO not set"
    headers = {
        "Authorization": f"Bearer {s.github_token}",
        "Accept": "application/vnd.github+json",
    }
    base_url = f"https://api.github.com/repos/{s.github_repo}"
    try:
        with httpx.Client(timeout=10.0, headers=headers) as client:
            user_resp = client.get("https://api.github.com/user")
            if user_resp.status_code != 200:
                msg = user_resp.json().get("message", "")
                return False, f"GET /user returned {user_resp.status_code} ({msg})"

            repo_resp = client.get(base_url)
            if repo_resp.status_code != 200:
                msg = repo_resp.json().get("message", "")
                return False, f"GET /repos/{s.github_repo} returned {repo_resp.status_code} ({msg})"
            perms = repo_resp.json().get("permissions")
            perm_note = f"permissions={perms}" if perms else "permissions=not verifiable"

            branch_resp = client.get(f"{base_url}/branches/{s.github_base_branch}")
            if branch_resp.status_code != 200:
                return False, f"Base branch '{s.github_base_branch}' returned {branch_resp.status_code}"

            dir_resp = client.get(f"{base_url}/contents/services/payment_api")
            if dir_resp.status_code != 200:
                return False, f"services/payment_api/ returned {dir_resp.status_code}"

        return True, f"Repo {s.github_repo} OK ({perm_note})"
    except Exception as exc:
        return False, f"GitHub failed ({type(exc).__name__})"


def check_services_health() -> tuple[bool, str]:
    """Check payment_api (:8001) and backend (:8000) /health endpoints."""
    try:
        with httpx.Client(timeout=5.0, trust_env=False) as client:
            p = client.get("http://127.0.0.1:8001/health")
            b = client.get("http://127.0.0.1:8000/health")
        if p.status_code != 200 or b.status_code != 200:
            return False, f"payment_api={p.status_code}, backend={b.status_code}"
        return True, "payment_api (:8001) and backend (:8000) healthy"
    except Exception as exc:
        return False, f"Health check failed ({type(exc).__name__})"


def check_api_key_enforcement() -> tuple[bool, str]:
    """Confirm backend rejects unauthenticated write requests with 401/403."""
    try:
        with httpx.Client(timeout=5.0, trust_env=False) as client:
            resp = client.post(
                "http://127.0.0.1:8000/api/v1/detection/evaluate",
                json={"service_name": "preflight-check", "samples": []},
            )
        if resp.status_code in {401, 403}:
            return True, f"Unauthenticated write rejected ({resp.status_code})"
        return False, f"Expected 401/403 without X-API-Key, got {resp.status_code}"
    except Exception as exc:
        return False, f"Auth check failed ({type(exc).__name__})"


def run_all() -> int:
    """Execute all preflight checks and return 0 if all pass, else 1."""
    checks = [
        ("env_vars", check_env_vars),
        ("dns", check_dns),
        ("db_alembic", check_db_and_alembic),
        ("gemini", check_gemini),
        ("github", check_github),
        ("services_health", check_services_health),
        ("api_key_auth", check_api_key_enforcement),
    ]
    all_ok = True
    for name, fn in checks:
        ok, msg = fn()
        status = "PASS" if ok else "FAIL"
        print(f"[{status}] {name}: {msg}")
        if not ok:
            all_ok = False
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(run_all())
