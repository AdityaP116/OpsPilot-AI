"""Independently runnable Synthetic Payment API with fault injection and telemetry."""

import asyncio
import os
import random
import time
import uuid
from decimal import Decimal

from fastapi import FastAPI, HTTPException, Request, Response, status
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from app.telemetry import TelemetryCollector

APP_ENV = os.getenv("APP_ENV", "development").lower()
SERVICE_NAME = "payment-api"

app = FastAPI(title="Synthetic Payment API", version="0.1.0")
telemetry = TelemetryCollector(service_name=SERVICE_NAME)


class FaultConfig(BaseModel):
    """Fault injection configuration."""

    error_rate: float = Field(default=0.0, ge=0.0, le=1.0, description="Probability of HTTP 500 (0-1).")
    latency_ms: int = Field(default=0, ge=0, le=30000, description="Artificial delay in milliseconds.")
    timeout: bool = Field(default=False, description="Simulate request timeout (504).")


class PaymentCreate(BaseModel):
    """Request payload for creating a payment."""

    amount: Decimal = Field(..., gt=0)
    currency: str = Field(default="USD", min_length=3, max_length=3)
    customer_id: str = Field(..., min_length=1, max_length=64)


class PaymentResponse(BaseModel):
    """Payment resource response."""

    payment_id: str
    amount: Decimal
    currency: str
    customer_id: str
    status: str


_fault_state = FaultConfig()
_payments: dict[str, PaymentResponse] = {}


@app.middleware("http")
async def telemetry_middleware(request: Request, call_next) -> Response:
    """Record latency, status code, and trace ID for every request."""
    trace_id = request.headers.get("X-Trace-Id", str(uuid.uuid4()))
    start = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = (time.perf_counter() - start) * 1000.0
    if request.url.path != "/metrics" and not request.url.path.startswith("/admin"):
        telemetry.record(
            status_code=response.status_code,
            latency_ms=elapsed_ms,
            trace_id=trace_id,
            path=request.url.path,
        )
    response.headers["X-Trace-Id"] = trace_id
    return response


async def _apply_faults() -> None:
    """Apply configured latency, timeout, or HTTP 500 faults."""
    if _fault_state.latency_ms > 0:
        await asyncio.sleep(_fault_state.latency_ms / 1000.0)
    if _fault_state.timeout:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="Simulated upstream payment gateway timeout.",
        )
    if _fault_state.error_rate > 0 and random.random() < _fault_state.error_rate:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Simulated payment processing failure.",
        )


@app.get("/")
async def root() -> dict[str, str]:
    """Root endpoint with links to docs, health, and metrics."""
    return {
        "service": SERVICE_NAME,
        "docs": "/docs",
        "health": "/health",
        "metrics": "/metrics",
    }


@app.get("/favicon.ico", include_in_schema=False)
async def favicon() -> Response:
    """Return empty 204 for browser favicon requests."""
    return Response(status_code=204)


@app.get("/health")
async def health() -> dict[str, str]:
    """Liveness endpoint."""
    return {"status": "healthy", "service": SERVICE_NAME}


@app.post("/payments", response_model=PaymentResponse, status_code=status.HTTP_201_CREATED)
async def create_payment(payload: PaymentCreate) -> PaymentResponse:
    """Create a synthetic payment."""
    await _apply_faults()
    payment_id = f"pay_{uuid.uuid4().hex[:12]}"
    payment = PaymentResponse(
        payment_id=payment_id,
        amount=payload.amount,
        currency=payload.currency.upper(),
        customer_id=payload.customer_id,
        status="succeeded",
    )
    _payments[payment_id] = payment
    return payment


@app.get("/payments/{payment_id}", response_model=PaymentResponse)
async def get_payment(payment_id: str) -> PaymentResponse:
    """Retrieve a synthetic payment by ID."""
    await _apply_faults()
    payment = _payments.get(payment_id)
    if payment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found")
    return payment


@app.post("/admin/inject-fault")
async def inject_fault(config: FaultConfig) -> dict[str, object]:
    """Inject faults (restricted to local development environment)."""
    if APP_ENV != "development":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Fault injection is restricted to the development environment.",
        )
    _fault_state.error_rate = config.error_rate
    _fault_state.latency_ms = config.latency_ms
    _fault_state.timeout = config.timeout
    return {"status": "fault_injected", "config": _fault_state.model_dump()}


@app.post("/admin/reset")
async def reset_faults() -> dict[str, str]:
    """Reset injected faults and telemetry."""
    if APP_ENV != "development":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Fault reset is restricted to the development environment.",
        )
    _fault_state.error_rate = 0.0
    _fault_state.latency_ms = 0
    _fault_state.timeout = False
    telemetry.reset()
    return {"status": "reset"}


@app.get("/metrics", response_class=PlainTextResponse)
async def metrics() -> str:
    """Expose Prometheus-compatible metrics."""
    return telemetry.to_prometheus()
