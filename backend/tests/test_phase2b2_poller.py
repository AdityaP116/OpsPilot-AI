"""Tests for Phase 2B.2: Async TelemetryPoller and target availability monitoring."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from sqlalchemy.orm import Session

from app.services.telemetry_poller import (
    TargetHealthState,
    TelemetryPoller,
    parse_prometheus_metrics,
)


def _prom_text(total: int, s200: int = 0, s500: int = 0, avg_lat: float = 20.0) -> str:
    lines = [
        f'http_requests_total{{service="payment-api"}} {total}',
        f'http_requests_by_status_total{{service="payment-api",status="200"}} {s200}',
        f'http_requests_by_status_total{{service="payment-api",status="500"}} {s500}',
        f'http_request_latency_avg_ms{{service="payment-api"}} {avg_lat:.2f}',
    ]
    return "\n".join(lines) + "\n"


def test_parse_prometheus_metrics_valid_and_invalid() -> None:
    """Valid Prometheus text parses counters; missing http_requests_total raises ValueError."""
    parsed = parse_prometheus_metrics(_prom_text(10, s200=8, s500=2, avg_lat=45.5))
    assert parsed.total_requests == 10
    assert parsed.status_counts[200] == 8
    assert parsed.status_counts[500] == 2
    assert parsed.avg_latency_ms == 45.5

    with pytest.raises(ValueError):
        parse_prometheus_metrics("# empty\n")


@pytest.mark.anyio
async def test_poller_deltas_resets_zero_traffic_and_detection(db_session: Session) -> None:
    """Poller computes interval deltas, handles resets & zero traffic, and triggers DetectionService."""
    poller = TelemetryPoller(targets={"payment-api": "http://localhost:8001/metrics"})
    poller._client = AsyncMock(spec=httpx.AsyncClient)

    evaluated_batches: list[int] = []

    def fake_evaluate(service_name: str, samples: list) -> None:
        evaluated_batches.append(len(samples))

    poller._evaluate_samples = fake_evaluate  # type: ignore[method-assign]

    with patch("app.services.telemetry_poller.get_session_factory", return_value=lambda: db_session):
        # 1. Initial baseline (total=5) -> HEALTHY_IDLE, no evaluation
        poller._client.get = AsyncMock(return_value=MagicMock(text=_prom_text(5, s200=5), raise_for_status=lambda: None))
        assert await poller.poll_target_once("payment-api") == TargetHealthState.HEALTHY_IDLE
        assert evaluated_batches == []

        # 2. Zero traffic (total=5) -> HEALTHY_IDLE, no evaluation
        assert await poller.poll_target_once("payment-api") == TargetHealthState.HEALTHY_IDLE
        assert evaluated_batches == []

        # 3. Normal delta (+6 requests: 1x200, 5x500) -> HEALTHY_ACTIVE, evaluates 6 samples
        poller._client.get = AsyncMock(return_value=MagicMock(text=_prom_text(11, s200=6, s500=5), raise_for_status=lambda: None))
        assert await poller.poll_target_once("payment-api") == TargetHealthState.HEALTHY_ACTIVE
        assert evaluated_batches == [6]

        # 4. Counter reset (total=2 < prev_total=11) -> re-establishes baseline, no negative delta
        poller._client.get = AsyncMock(return_value=MagicMock(text=_prom_text(2, s200=2, s500=0), raise_for_status=lambda: None))
        assert await poller.poll_target_once("payment-api") == TargetHealthState.HEALTHY_IDLE
        assert evaluated_batches == [6]

    await poller.stop()


@pytest.mark.anyio
async def test_poller_availability_failures_and_recovery(db_session: Session) -> None:
    """Poller tracks timeout, connection error, invalid metrics, and recovery."""
    poller = TelemetryPoller(targets={"payment-api": "http://localhost:8001/metrics"})
    poller._client = AsyncMock(spec=httpx.AsyncClient)

    with patch("app.services.telemetry_poller.get_session_factory", return_value=lambda: db_session):
        # Timeout
        poller._client.get = AsyncMock(side_effect=httpx.ReadTimeout("timed out"))
        assert await poller.poll_target_once("payment-api") == TargetHealthState.TIMEOUT

        # Connection error
        poller._client.get = AsyncMock(side_effect=httpx.ConnectError("refused"))
        assert await poller.poll_target_once("payment-api") == TargetHealthState.UNREACHABLE

        # Invalid metrics
        poller._client.get = AsyncMock(return_value=MagicMock(text="garbage", raise_for_status=lambda: None))
        assert await poller.poll_target_once("payment-api") == TargetHealthState.INVALID_METRICS

        # Recovery
        poller._client.get = AsyncMock(return_value=MagicMock(text=_prom_text(1, s200=1), raise_for_status=lambda: None))
        assert await poller.poll_target_once("payment-api") == TargetHealthState.RECOVERING

    await poller.stop()


@pytest.mark.anyio
async def test_poller_start_and_graceful_shutdown() -> None:
    """Poller starts one task per target and cancels cleanly on stop()."""
    poller = TelemetryPoller(
        targets={"payment-api": "http://localhost:8001/metrics"},
        interval_seconds=60,
    )
    with patch.object(poller, "poll_target_once", new=AsyncMock(return_value=TargetHealthState.HEALTHY_IDLE)):
        await poller.start()
        assert len(poller._tasks) == 1
        await asyncio.sleep(0.05)
        await poller.stop()
        assert len(poller._tasks) == 0
        assert poller._client is None
