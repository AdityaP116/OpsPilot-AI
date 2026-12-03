"""Best-effort, non-blocking n8n webhook notifier for incident lifecycle events."""

from __future__ import annotations

import asyncio
from collections import OrderedDict
import hashlib
import hmac
import json
import logging
import re
import threading
import time
from urllib.parse import urlparse

from fastapi import BackgroundTasks
import httpx

from app.core.config import get_settings
from app.core.security import redact_secrets

logger = logging.getLogger(__name__)

ALLOWED_EVENTS = frozenset(
    {"incident_opened", "pr_ready", "verified_resolved", "verification_failed"}
)
MAX_PAYLOAD_BYTES = 4096
MAX_FIELD_LEN = 200
MAX_URL_LEN = 500
MAX_DEDUP_ENTRIES = 2048
WEBHOOK_TIMEOUT_SECONDS = 3.0

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")
_DEDUP_CACHE: OrderedDict[tuple[str, ...], float] = OrderedDict()
_DEDUP_LOCK = threading.Lock()
_BACKGROUND_TASKS: set[asyncio.Task[None]] = set()


def _clean_str(value: str | None, max_len: int = MAX_FIELD_LEN) -> str:
    """Strip control characters, redact secrets, and cap length."""
    if not value:
        return ""
    cleaned = _CONTROL_CHARS_RE.sub("", str(value)).strip()
    cleaned = redact_secrets(cleaned)
    return cleaned[:max_len]


def validate_webhook_url(url: str | None) -> str | None:
    """Require https, allowing http only for localhost/loopback."""
    if not url or not url.strip():
        return None
    candidate = url.strip()
    parsed = urlparse(candidate)
    if not parsed.netloc or not parsed.hostname:
        return None
    host = parsed.hostname.lower()
    if parsed.scheme == "https":
        return candidate
    if parsed.scheme == "http" and host in {"localhost", "127.0.0.1", "::1"}:
        return candidate
    return None


def validate_dashboard_base_url(url: str | None) -> str:
    """Validate DASHBOARD_BASE_URL (http/https with host only, no query/fragment)."""
    fallback = "http://localhost:3000"
    if not url or not url.strip():
        return fallback
    candidate = url.strip().rstrip("/")
    parsed = urlparse(candidate)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc or not parsed.hostname:
        return fallback
    if parsed.query or parsed.fragment:
        return fallback
    return candidate


def _dedup_key(
    incident_id: str,
    event_type: str,
    remediation_id: str | None = None,
) -> tuple[str, ...]:
    """Build bounded deduplication key."""
    if event_type == "incident_opened":
        return (incident_id, event_type)
    return (incident_id, event_type, remediation_id or "")


def _is_duplicate_and_record(key: tuple[str, ...]) -> bool:
    """Return True if key was already seen; otherwise record it with bounded size."""
    with _DEDUP_LOCK:
        if key in _DEDUP_CACHE:
            _DEDUP_CACHE.move_to_end(key)
            return True
        _DEDUP_CACHE[key] = time.time()
        while len(_DEDUP_CACHE) > MAX_DEDUP_ENTRIES:
            _DEDUP_CACHE.popitem(last=False)
        return False


def clear_dedup_cache() -> None:
    """Clear the deduplication cache (for tests)."""
    with _DEDUP_LOCK:
        _DEDUP_CACHE.clear()


def build_signed_request(
    *,
    event_type: str,
    incident_id: str,
    incident_number: str,
    service: str,
    severity: str,
    status: str,
    pr_url: str | None = None,
    secret: str | None = None,
    dashboard_base_url: str | None = None,
    timestamp: str | None = None,
) -> tuple[bytes, dict[str, str]] | None:
    """Build serialized JSON body and headers (including HMAC signature if secret set)."""
    if event_type not in ALLOWED_EVENTS:
        return None

    base_url = validate_dashboard_base_url(dashboard_base_url)
    payload: dict[str, str] = {
        "event_type": event_type,
        "incident_number": _clean_str(incident_number, 64),
        "service": _clean_str(service, 128),
        "severity": _clean_str(severity, 32),
        "status": _clean_str(status, 32),
        "dashboard_url": _clean_str(f"{base_url}/incidents/{incident_id}", MAX_URL_LEN),
    }
    if event_type == "pr_ready" and pr_url:
        payload["pr_url"] = _clean_str(pr_url, MAX_URL_LEN)

    body_bytes = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    if len(body_bytes) > MAX_PAYLOAD_BYTES:
        logger.warning("n8n notifier payload exceeded %d bytes; dropping event=%s", MAX_PAYLOAD_BYTES, event_type)
        return None

    headers: dict[str, str] = {"Content-Type": "application/json"}
    if secret and secret.strip():
        ts = timestamp or str(int(time.time()))
        signed_data = f"{ts}.".encode("utf-8") + body_bytes
        sig = hmac.new(secret.strip().encode("utf-8"), signed_data, hashlib.sha256).hexdigest()
        headers["X-OpsPilot-Timestamp"] = ts
        headers["X-OpsPilot-Signature"] = f"sha256={sig}"

    return body_bytes, headers


async def _send_async(url: str, body_bytes: bytes, headers: dict[str, str], event_type: str) -> None:
    """Send webhook asynchronously without ever raising or logging URL/secret."""
    try:
        async with httpx.AsyncClient(timeout=WEBHOOK_TIMEOUT_SECONDS, follow_redirects=False) as client:
            resp = await client.post(url, content=body_bytes, headers=headers)
            if resp.status_code >= 400:
                logger.warning("n8n webhook returned status=%d for event=%s", resp.status_code, event_type)
    except Exception as exc:
        logger.warning("n8n webhook failed (%s) for event=%s", type(exc).__name__, event_type)


def _send_sync(url: str, body_bytes: bytes, headers: dict[str, str], event_type: str) -> None:
    """Send webhook synchronously in a background thread without ever raising or logging URL/secret."""
    try:
        with httpx.Client(timeout=WEBHOOK_TIMEOUT_SECONDS, follow_redirects=False) as client:
            resp = client.post(url, content=body_bytes, headers=headers)
            if resp.status_code >= 400:
                logger.warning("n8n webhook returned status=%d for event=%s", resp.status_code, event_type)
    except Exception as exc:
        logger.warning("n8n webhook failed (%s) for event=%s", type(exc).__name__, event_type)


def schedule_notification(
    *,
    event_type: str,
    incident_id: str,
    incident_number: str,
    service: str,
    severity: str,
    status: str,
    pr_url: str | None = None,
    remediation_id: str | None = None,
    background_tasks: BackgroundTasks | None = None,
) -> bool:
    """Schedule a non-blocking n8n webhook notification if enabled and not duplicate.

    Returns True if scheduled, False if disabled/invalid/duplicate.
    Never raises into the caller.
    """
    try:
        settings = get_settings()
        url = validate_webhook_url(settings.notify_webhook_url)
        if not url:
            return False

        key = _dedup_key(incident_id, event_type, remediation_id)
        if _is_duplicate_and_record(key):
            return False

        built = build_signed_request(
            event_type=event_type,
            incident_id=incident_id,
            incident_number=incident_number,
            service=service,
            severity=severity,
            status=status,
            pr_url=pr_url,
            secret=settings.notify_webhook_secret,
            dashboard_base_url=settings.dashboard_base_url,
        )
        if built is None:
            return False
        body_bytes, headers = built

        if background_tasks is not None:
            background_tasks.add_task(_send_async, url, body_bytes, headers, event_type)
            return True

        try:
            loop = asyncio.get_running_loop()
            task = loop.create_task(_send_async(url, body_bytes, headers, event_type))
            _BACKGROUND_TASKS.add(task)
            task.add_done_callback(_BACKGROUND_TASKS.discard)
            return True
        except RuntimeError:
            thread = threading.Thread(
                target=_send_sync,
                args=(url, body_bytes, headers, event_type),
                daemon=True,
            )
            thread.start()
            return True
    except Exception as exc:
        logger.warning("n8n notifier scheduling failed (%s)", type(exc).__name__)
        return False
