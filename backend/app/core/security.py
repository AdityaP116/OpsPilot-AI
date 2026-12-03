"""Security helpers for secret redaction and prompt-delimiter sanitization."""

import re
from urllib.parse import urlparse

from app.core.config import get_settings

_SECRET_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE), r"\1[REDACTED]"),
    (re.compile(r"(?i)(authorization|cookie)\s*:\s*[^\r\n]+"), r"\1: [REDACTED]"),
    (
        re.compile(r"\b((?:ghp|gho|ghs|ghu|ghr)_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b"),
        "[REDACTED_GITHUB_TOKEN]",
    ),
    (re.compile(r"\b(AIza[0-9A-Za-z\-_]{20,})\b"), "[REDACTED_GOOGLE_KEY]"),
    (re.compile(r"\b(npg_[A-Za-z0-9]{10,})\b"), "[REDACTED_DB_PASS]"),
    (re.compile(r"\b(sk-[A-Za-z0-9]{16,})\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"), "[REDACTED_JWT]"),
    (re.compile(r"(postgresql(?:\+\w+)?://[^:\s]+:)[^@\s]+(@)"), r"\1[REDACTED]\2"),
    (re.compile(r"(?i)(api_key|password|secret|token)\s*[:=]\s*['\"]?[^\s'\"]+"), r"\1=[REDACTED]"),
]


def redact_secrets(text: str) -> str:
    """Redact common secret patterns and configured runtime secrets."""
    result = text
    for pattern, replacement in _SECRET_PATTERNS:
        result = pattern.sub(replacement, result)

    settings = get_settings()
    exact_secrets = [
        settings.api_key,
        settings.gemini_api_key,
        settings.github_token,
        settings.secret_key,
        settings.notify_webhook_url,
        settings.notify_webhook_secret,
    ]
    if settings.database_url:
        pw = urlparse(settings.database_url).password
        if pw:
            exact_secrets.append(pw)
    for secret in exact_secrets:
        if secret and len(secret) >= 6 and secret in result:
            result = result.replace(secret, "[REDACTED]")
    return result


def sanitize_untrusted(text: str) -> str:
    """Redact secrets and neutralize opening/closing untrusted-data XML delimiters."""
    redacted = redact_secrets(text)
    return re.sub(r"<\s*(/?)\s*untrusted_", r"&lt;\1untrusted_", redacted, flags=re.IGNORECASE)
