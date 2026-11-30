"""Tests for Phase 2B.6: Operational Reliability Engineering."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from sqlalchemy.exc import OperationalError

from app.services.telemetry_poller import TargetHealthState, TelemetryPoller


@pytest.mark.anyio
async def test_poller_prevents_duplicate_start_and_stops_bounded() -> None:
    """Calling start() twice does not spawn duplicate tasks; stop() is bounded."""
    poller = TelemetryPoller(
        targets={"payment-api": "http://localhost:8001/metrics"},
        interval_seconds=60,
    )
    with patch.object(poller, "poll_target_once", new=AsyncMock(return_value=TargetHealthState.HEALTHY_IDLE)):
        await poller.start()
        assert len(poller._tasks) == 1
        await poller.start()  # second call is a no-op
        assert len(poller._tasks) == 1
        await asyncio.sleep(0.02)
        await poller.stop(timeout_seconds=2.0)
        assert len(poller._tasks) == 0


@pytest.mark.anyio
async def test_poller_survives_database_operational_error() -> None:
    """Transient DB OperationalError during polling is logged without crashing or corrupting state."""
    poller = TelemetryPoller(
        targets={"payment-api": "http://localhost:8001/metrics"},
        failure_threshold=1,
    )
    poller._client = AsyncMock(spec=httpx.AsyncClient)
    poller._client.get = AsyncMock(side_effect=httpx.ConnectError("down"))

    mock_session = MagicMock()
    mock_session.scalar.side_effect = OperationalError("SELECT 1", {}, Exception("db down"))

    with patch("app.services.telemetry_poller.get_session_factory", return_value=lambda: mock_session):
        state = await poller.poll_target_once("payment-api")

    assert state == TargetHealthState.UNREACHABLE
    mock_session.rollback.assert_called_once()
    mock_session.close.assert_called_once()
    await poller.stop()
