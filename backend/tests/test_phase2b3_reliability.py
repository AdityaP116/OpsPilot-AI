"""Tests for Phase 2B.3: Interval Latency Accuracy, Availability Incidents, and Recovery."""

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.base import Base
from app.models.incident import Incident, IncidentStatus
from app.models.incident_evidence import IncidentEvidence
from app.services.telemetry_poller import AVAILABILITY_SOURCE, TargetHealthState, TelemetryPoller


def _prom(total: int, s200: int = 0, s500: int = 0, avg_lat: float = 20.0, sum_lat: float | None = None) -> str:
    lines = [
        f'http_requests_total{{service="payment-api"}} {total}',
        f'http_requests_by_status_total{{service="payment-api",status="200"}} {s200}',
        f'http_requests_by_status_total{{service="payment-api",status="500"}} {s500}',
        f'http_request_latency_avg_ms{{service="payment-api"}} {avg_lat:.2f}',
    ]
    if sum_lat is not None:
        lines.append(f'http_request_latency_sum_ms{{service="payment-api"}} {sum_lat:.2f}')
    return "\n".join(lines) + "\n"


def _make_session_factory() -> tuple[sessionmaker[Session], object]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False), engine


@pytest.mark.anyio
async def test_interval_latency_and_missing_sum_and_reset() -> None:
    """Interval latency uses cumulative sum delta; missing sum does not fall back to avg; reset skips."""
    factory, engine = _make_session_factory()
    poller = TelemetryPoller(targets={"payment-api": "http://localhost:8001/metrics"})
    poller._client = AsyncMock(spec=httpx.AsyncClient)

    captured_latencies: list[float] = []
    poller._evaluate_samples = lambda svc, samples: captured_latencies.extend(s.latency_ms for s in samples)  # type: ignore[method-assign]

    with patch("app.services.telemetry_poller.get_session_factory", return_value=factory):
        # Baseline: total=10, sum=1000ms (avg=100ms)
        poller._client.get = AsyncMock(return_value=MagicMock(text=_prom(10, s200=10, avg_lat=100.0, sum_lat=1000.0), raise_for_status=lambda: None))
        await poller.poll_target_once("payment-api")

        # Next scrape: total=12 (+2), sum=1600ms (+600ms -> 300ms interval avg, NOT 133.33ms cumulative avg)
        poller._client.get = AsyncMock(return_value=MagicMock(text=_prom(12, s200=12, avg_lat=133.33, sum_lat=1600.0), raise_for_status=lambda: None))
        await poller.poll_target_once("payment-api")
        assert captured_latencies == [300.0, 300.0]

        # Latency sum reset (sum=100 < prev 1600) -> skips evaluation
        poller._client.get = AsyncMock(return_value=MagicMock(text=_prom(15, s200=15, avg_lat=10.0, sum_lat=100.0), raise_for_status=lambda: None))
        await poller.poll_target_once("payment-api")
        assert len(captured_latencies) == 2

        # Missing latency_sum_ms -> does NOT fall back to avg_lat=999.0
        poller._client.get = AsyncMock(return_value=MagicMock(text=_prom(16, s200=16, avg_lat=999.0, sum_lat=None), raise_for_status=lambda: None))
        await poller.poll_target_once("payment-api")
        assert captured_latencies[-1] == 0.0

    await poller.stop()
    engine.dispose()


@pytest.mark.anyio
async def test_availability_failure_and_recovery_thresholds() -> None:
    """3rd failure creates incident; 4th appends evidence; 1st success -> RECOVERING; 2nd -> RESOLVED."""
    factory, engine = _make_session_factory()
    poller = TelemetryPoller(
        targets={"payment-api": "http://localhost:8001/metrics"},
        failure_threshold=3,
        recovery_threshold=2,
    )
    poller._client = AsyncMock(spec=httpx.AsyncClient)

    with patch("app.services.telemetry_poller.get_session_factory", return_value=factory):
        poller._client.get = AsyncMock(side_effect=httpx.ConnectError("down"))

        # Failures 1 & 2: no incident yet
        assert await poller.poll_target_once("payment-api") == TargetHealthState.UNREACHABLE
        assert await poller.poll_target_once("payment-api") == TargetHealthState.UNREACHABLE
        with factory() as db:
            assert db.scalars(select(Incident)).all() == []

        # Failure 3: creates 1 availability incident + 1 evidence
        assert await poller.poll_target_once("payment-api") == TargetHealthState.UNREACHABLE
        with factory() as db:
            incs = db.scalars(select(Incident)).all()
            assert len(incs) == 1
            assert incs[0].source == AVAILABILITY_SOURCE
            assert len(db.scalars(select(IncidentEvidence)).all()) == 1

        # Failure 4: appends evidence, no duplicate incident
        assert await poller.poll_target_once("payment-api") == TargetHealthState.UNREACHABLE
        with factory() as db:
            assert len(db.scalars(select(Incident)).all()) == 1
            assert len(db.scalars(select(IncidentEvidence)).all()) == 2

        # 1st success (zero-traffic scrape): RECOVERING, incident still open
        poller._client.get = AsyncMock(return_value=MagicMock(text=_prom(0, sum_lat=0.0), raise_for_status=lambda: None))
        assert await poller.poll_target_once("payment-api") == TargetHealthState.RECOVERING
        with factory() as db:
            inc = db.scalar(select(Incident))
            assert inc is not None and inc.status == IncidentStatus.DETECTED

        # Failure during recovery resets consecutive_successes
        poller._client.get = AsyncMock(side_effect=httpx.ReadTimeout("timeout"))
        assert await poller.poll_target_once("payment-api") == TargetHealthState.TIMEOUT
        assert poller.targets["payment-api"].consecutive_successes == 0

        # 2 consecutive successes -> RESOLVED + recovery evidence
        poller._client.get = AsyncMock(return_value=MagicMock(text=_prom(0, sum_lat=0.0), raise_for_status=lambda: None))
        assert await poller.poll_target_once("payment-api") == TargetHealthState.RECOVERING
        await poller.poll_target_once("payment-api")
        with factory() as db:
            inc = db.scalar(select(Incident))
            assert inc is not None and inc.status == IncidentStatus.RESOLVED

    await poller.stop()
    engine.dispose()


def test_alembic_migrations_upgrade_and_downgrade_sqlite(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify Alembic upgrade head and downgrade 0004 work cleanly on SQLite."""
    db_file = tmp_path / "mig_test.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file}")

    from app.core.config import get_settings
    get_settings.cache_clear()

    backend_dir = Path(__file__).resolve().parents[1]
    cfg = Config(str(backend_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_dir / "migrations"))
    cfg.set_main_option("version_path_separator", "os")

    command.upgrade(cfg, "head")
    command.downgrade(cfg, "0004_unique_open_incident")
    command.upgrade(cfg, "head")
    get_settings.cache_clear()
