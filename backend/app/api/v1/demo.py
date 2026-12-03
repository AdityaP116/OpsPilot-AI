"""Demo control endpoints for controlled fault injection against payment-api."""

from __future__ import annotations

from typing import Literal
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, status
import httpx
from pydantic import BaseModel, Field

from app.dependencies.auth import verify_api_key
from app.core.config import get_settings

router = APIRouter(
    prefix="/demo",
    tags=["demo"],
    dependencies=[Depends(verify_api_key)],
)


class DemoStartRequest(BaseModel):
    """Validated request to start a controlled fault in payment-api."""

    fault_type: Literal["http_500", "high_latency", "combined"]
    error_rate: float = Field(default=0.8, ge=0.0, le=1.0)
    latency_ms: int = Field(default=3000, ge=0, le=30000)
    duration_seconds: int = Field(default=60, ge=1, le=300)
    session_id: str | None = Field(default=None, max_length=64)


def _require_demo_enabled() -> str:
    """Enforce non-production, ENABLE_DEMO_CONTROLS=true, and return payment-api base URL."""
    settings = get_settings()
    if settings.app_env.lower() == "production":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demo controls are disabled in production.",
        )
    if not settings.enable_demo_controls:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demo controls are disabled (set ENABLE_DEMO_CONTROLS=true).",
        )
    target = settings.parsed_telemetry_targets.get("payment-api")
    if not target:
        return "http://127.0.0.1:8001"
    parsed = urlparse(target)
    return f"{parsed.scheme}://{parsed.netloc}"


async def _forward_payment_api(method: str, path: str, json_body: dict | None = None) -> dict:
    """Forward request to payment-api admin endpoint without redirects."""
    base_url = _require_demo_enabled()
    try:
        async with httpx.AsyncClient(timeout=5.0, follow_redirects=False, trust_env=False) as client:
            resp = await client.request(method, f"{base_url}{path}", json=json_body)
            data = resp.json() if resp.content else {}
            if resp.status_code >= 400:
                raise HTTPException(
                    status_code=resp.status_code,
                    detail=data.get("detail", f"payment-api returned HTTP {resp.status_code}"),
                )
            return data
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Unable to reach payment-api: {type(exc).__name__}",
        ) from exc


@router.get("/status")
async def get_demo_status() -> dict:
    """Return demo mode status and active payment-api fault state."""
    settings = get_settings()
    base_status = await _forward_payment_api("GET", "/admin/status")
    return {
        "demo_enabled": settings.enable_demo_controls,
        "app_env": settings.app_env,
        "target_service": "payment-api",
        **base_status,
    }


@router.post("/start")
async def start_demo_fault(payload: DemoStartRequest) -> dict:
    """Activate a bounded fault in payment-api."""
    fault_payload = {
        "error_rate": payload.error_rate if payload.fault_type in {"http_500", "combined"} else 0.0,
        "latency_ms": payload.latency_ms if payload.fault_type in {"high_latency", "combined"} else 0,
        "timeout": False,
        "duration_seconds": payload.duration_seconds,
    }
    return await _forward_payment_api("POST", "/admin/inject-fault", json_body=fault_payload)


@router.post("/stop")
async def stop_demo_fault() -> dict:
    """Immediately stop active fault injection."""
    return await _forward_payment_api("POST", "/admin/stop")


@router.post("/reset")
async def reset_demo_state() -> dict:
    """Stop active fault injection and reset payment-api telemetry."""
    return await _forward_payment_api("POST", "/admin/reset")
