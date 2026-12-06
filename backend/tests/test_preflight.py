"""Unit tests for Stage 4A preflight script failure paths."""

from unittest.mock import patch

import pytest

from app.core.config import get_settings
from scripts import preflight


def test_check_env_vars_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    """check_env_vars fails when required env vars are empty."""
    monkeypatch.setenv("GITHUB_TOKEN", "")
    get_settings.cache_clear()
    try:
        ok, msg = preflight.check_env_vars()
        assert ok is False
        assert "GITHUB_TOKEN" in msg
    finally:
        get_settings.cache_clear()


def test_check_dns_failure(monkeypatch) -> None:
    """check_dns fails cleanly on socket.gaierror."""
    from app.core.config import get_settings

    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@db.example.com/neondb")
    get_settings.cache_clear()
    try:
        with patch("scripts.preflight.socket.getaddrinfo", side_effect=OSError("dns fail")):
            ok, msg = preflight.check_dns()
        assert ok is False
        assert "DNS resolution failed" in msg
    finally:
        get_settings.cache_clear()


def test_check_gemini_empty_response(monkeypatch: pytest.MonkeyPatch) -> None:
    """check_gemini fails on empty model response."""
    monkeypatch.setenv("GEMINI_API_KEY", "dummy")
    get_settings.cache_clear()
    try:
        with patch("scripts.preflight.genai.Client") as mock_cls:
            mock_cls.return_value.models.generate_content.return_value = type("R", (), {"text": ""})()
            ok, msg = preflight.check_gemini()
        assert ok is False
        assert "Empty response" in msg
    finally:
        get_settings.cache_clear()


def test_run_all_returns_nonzero_on_failure() -> None:
    """run_all exits 1 when any check fails."""
    with (
        patch("scripts.preflight.check_env_vars", return_value=(False, "missing")),
        patch("scripts.preflight.check_dns", return_value=(True, "ok")),
        patch("scripts.preflight.check_db_and_alembic", return_value=(True, "ok")),
        patch("scripts.preflight.check_gemini", return_value=(True, "ok")),
        patch("scripts.preflight.check_github", return_value=(True, "ok")),
        patch("scripts.preflight.check_services_health", return_value=(True, "ok")),
        patch("scripts.preflight.check_api_key_enforcement", return_value=(True, "ok")),
    ):
        assert preflight.run_all() == 1


def test_check_services_health_uses_trust_env_false() -> None:
    """check_services_health bypasses proxy env vars via trust_env=False."""
    with patch("scripts.preflight.httpx.Client") as mock_client:
        mock_client.return_value.__enter__.return_value.get.return_value = type(
            "R", (), {"status_code": 200}
        )()
        ok, _ = preflight.check_services_health()
    assert ok is True
    assert mock_client.call_args.kwargs.get("trust_env") is False
