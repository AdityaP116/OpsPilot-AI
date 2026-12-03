"""Application configuration using pydantic-settings."""

from functools import lru_cache
from typing import Literal
from urllib.parse import urlparse

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "OpsPilot AI"
    app_version: str = "0.1.0"
    app_env: Literal["development", "staging", "production", "test"] = "development"
    debug: bool = False

    database_url: str = ""
    cors_origins: str = "http://localhost:3000"
    secret_key: str = ""
    api_key: str = ""
    gemini_api_key: str = ""
    gemini_model: str = "gemini-4-hydrogen"

    telemetry_poll_enabled: bool = False
    telemetry_poll_interval_seconds: int = Field(default=10, ge=1, le=3600)
    telemetry_targets: str = ""
    telemetry_failure_threshold: int = Field(default=3, ge=1, le=100)
    telemetry_recovery_threshold: int = Field(default=2, ge=1, le=100)

    remediation_allowed_paths: str = "services/payment_api/app,backend/app"
    remediation_max_diff_chars: int = Field(default=8000, ge=200, le=50000)
    remediation_auto_merge: bool = False
    auto_create_pr: bool = False
    auto_merge_confidence_threshold: float = Field(default=0.85, ge=0.0, le=1.0)

    github_token: str = ""
    github_repo: str = ""
    github_base_branch: str = "main"
    notify_webhook_url: str | None = None
    notify_webhook_secret: str | None = None
    dashboard_base_url: str = "http://localhost:3000"
    enable_demo_controls: bool = False

    @field_validator("debug", mode="before")
    @classmethod
    def parse_debug(cls, v: object) -> bool:
        """Handle non-boolean environment values such as DEBUG=WARN."""
        if isinstance(v, bool):
            return v
        if isinstance(v, str):
            return v.strip().lower() in {"1", "true", "yes", "on"}
        return False

    @field_validator("cors_origins")
    @classmethod
    def validate_cors_origins(cls, v: str) -> str:
        """Ensure CORS origins string is normalized."""
        return v.strip()

    @property
    def cors_origin_list(self) -> list[str]:
        """Return parsed list of allowed CORS origins."""
        if not self.cors_origins:
            return []
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_development(self) -> bool:
        """Return True when running in development mode."""
        return self.app_env == "development"

    @property
    def parsed_telemetry_targets(self) -> dict[str, str]:
        """Parse and validate TELEMETRY_TARGETS (format: service=http://host:port/metrics,...)."""
        targets: dict[str, str] = {}
        if not self.telemetry_targets.strip():
            return targets
        for entry in self.telemetry_targets.split(","):
            entry = entry.strip()
            if not entry or "=" not in entry:
                continue
            name, url = entry.split("=", 1)
            name = name.strip()
            url = url.strip()
            parsed = urlparse(url)
            if name and parsed.scheme in {"http", "https"} and parsed.netloc:
                targets[name] = url
        return targets


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
