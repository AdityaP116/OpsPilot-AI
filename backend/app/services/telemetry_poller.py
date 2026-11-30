"""Async Prometheus telemetry poller for OpsPilot AI (single-instance in-process)."""

import asyncio
import logging
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum

import httpx

from app.database.session import get_session_factory
from app.schemas.detection import DetectionEvaluateRequest, TelemetrySample
from app.services.detection_service import DetectionService

logger = logging.getLogger(__name__)

_TOTAL_RE = re.compile(r'^http_requests_total\{[^}]*\}\s+([0-9]+(?:\.[0-9]+)?)$')
_STATUS_RE = re.compile(
    r'^http_requests_by_status_total\{[^}]*status="(\d{3})"[^}]*\}\s+([0-9]+(?:\.[0-9]+)?)$'
)
_AVG_LATENCY_RE = re.compile(r'^http_request_latency_avg_ms\{[^}]*\}\s+([0-9]+(?:\.[0-9]+)?)$')
_SUM_LATENCY_RE = re.compile(r'^http_request_latency_sum_ms\{[^}]*\}\s+([0-9]+(?:\.[0-9]+)?)$')


class TargetHealthState(str, Enum):
    """Availability state of a monitored telemetry target."""

    UNKNOWN = "unknown"
    HEALTHY_IDLE = "healthy_idle"
    HEALTHY_ACTIVE = "healthy_active"
    UNREACHABLE = "unreachable"
    TIMEOUT = "timeout"
    INVALID_METRICS = "invalid_metrics"
    RECOVERING = "recovering"


@dataclass
class ParsedPrometheusMetrics:
    """Parsed Prometheus counter and latency snapshot."""

    total_requests: int
    status_counts: Counter[int]
    avg_latency_ms: float
    latency_sum_ms: float | None = None


@dataclass
class TargetState:
    """Per-target polling baseline and availability state."""

    service_name: str
    url: str
    prev_total: int | None = None
    prev_status_counts: Counter[int] = field(default_factory=Counter)
    prev_latency_sum_ms: float | None = None
    health_state: TargetHealthState = TargetHealthState.UNKNOWN
    consecutive_failures: int = 0


def parse_prometheus_metrics(text: str) -> ParsedPrometheusMetrics:
    """Parse Prometheus text exposition format into structured counters."""
    total_requests: int | None = None
    status_counts: Counter[int] = Counter()
    avg_latency_ms: float = 0.0
    latency_sum_ms: float | None = None

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if m := _TOTAL_RE.match(line):
            total_requests = int(float(m.group(1)))
        elif m := _STATUS_RE.match(line):
            status_counts[int(m.group(1))] = int(float(m.group(2)))
        elif m := _AVG_LATENCY_RE.match(line):
            avg_latency_ms = float(m.group(1))
        elif m := _SUM_LATENCY_RE.match(line):
            latency_sum_ms = float(m.group(1))

    if total_requests is None:
        raise ValueError("Missing required metric: http_requests_total")

    return ParsedPrometheusMetrics(
        total_requests=total_requests,
        status_counts=status_counts,
        avg_latency_ms=avg_latency_ms,
        latency_sum_ms=latency_sum_ms,
    )


class TelemetryPoller:
    """In-process async poller that scrapes configured Prometheus targets."""

    def __init__(
        self,
        targets: dict[str, str],
        interval_seconds: int = 10,
        request_timeout_seconds: float = 5.0,
    ) -> None:
        self.targets = {
            name: TargetState(service_name=name, url=url)
            for name, url in targets.items()
        }
        self.interval_seconds = interval_seconds
        self.request_timeout_seconds = request_timeout_seconds
        self._client: httpx.AsyncClient | None = None
        self._tasks: list[asyncio.Task[None]] = []
        self._stop_event = asyncio.Event()

    async def start(self) -> None:
        """Start managed AsyncClient and one polling task per target."""
        if not self.targets:
            logger.info("TelemetryPoller enabled but no valid targets configured.")
            return
        self._stop_event.clear()
        self._client = httpx.AsyncClient(timeout=self.request_timeout_seconds)
        for name in self.targets:
            task = asyncio.create_task(self._poll_loop(name), name=f"poller-{name}")
            self._tasks.append(task)
        logger.info("TelemetryPoller started for %d target(s).", len(self.targets))

    async def stop(self) -> None:
        """Gracefully cancel polling tasks and close AsyncClient."""
        self._stop_event.set()
        for task in self._tasks:
            task.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks.clear()
        if self._client is not None:
            await self._client.aclose()
            self._client = None
        logger.info("TelemetryPoller stopped.")

    async def _poll_loop(self, service_name: str) -> None:
        """Non-overlapping per-target polling loop."""
        while not self._stop_event.is_set():
            try:
                await self.poll_target_once(service_name)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Unexpected error in poller loop for %s", service_name)
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=self.interval_seconds)
            except asyncio.TimeoutError:
                pass

    async def poll_target_once(self, service_name: str) -> TargetHealthState:
        """Scrape one target once, compute interval deltas, and invoke DetectionService."""
        state = self.targets[service_name]
        assert self._client is not None, "TelemetryPoller.start() must be called first"

        try:
            resp = await self._client.get(state.url)
            resp.raise_for_status()
            parsed = parse_prometheus_metrics(resp.text)
        except httpx.TimeoutException:
            state.consecutive_failures += 1
            state.health_state = TargetHealthState.TIMEOUT
            logger.warning("Scrape timeout for %s (%s)", service_name, state.url)
            return state.health_state
        except (httpx.ConnectError, httpx.HTTPStatusError, httpx.RequestError) as exc:
            state.consecutive_failures += 1
            state.health_state = TargetHealthState.UNREACHABLE
            logger.warning("Target %s unreachable: %s", service_name, type(exc).__name__)
            return state.health_state
        except ValueError as exc:
            state.consecutive_failures += 1
            state.health_state = TargetHealthState.INVALID_METRICS
            logger.warning("Invalid metrics from %s: %s", service_name, exc)
            return state.health_state

        was_failing = state.consecutive_failures > 0
        state.consecutive_failures = 0

        # First scrape or counter reset: establish baseline without emitting negative deltas
        if state.prev_total is None or parsed.total_requests < state.prev_total:
            state.prev_total = parsed.total_requests
            state.prev_status_counts = parsed.status_counts.copy()
            state.prev_latency_sum_ms = parsed.latency_sum_ms
            state.health_state = (
                TargetHealthState.RECOVERING if was_failing else TargetHealthState.HEALTHY_IDLE
            )
            return state.health_state

        delta_total = parsed.total_requests - state.prev_total
        if delta_total == 0:
            state.health_state = (
                TargetHealthState.RECOVERING if was_failing else TargetHealthState.HEALTHY_IDLE
            )
            return state.health_state

        # Compute interval average latency safely
        if (
            parsed.latency_sum_ms is not None
            and state.prev_latency_sum_ms is not None
            and parsed.latency_sum_ms >= state.prev_latency_sum_ms
        ):
            interval_latency_ms = (parsed.latency_sum_ms - state.prev_latency_sum_ms) / delta_total
        else:
            interval_latency_ms = parsed.avg_latency_ms

        now = datetime.now(timezone.utc)
        samples: list[TelemetrySample] = []
        for code, count in parsed.status_counts.items():
            prev_code_count = state.prev_status_counts.get(code, 0)
            delta_code = max(0, count - prev_code_count)
            for _ in range(delta_code):
                samples.append(
                    TelemetrySample(
                        timestamp=now,
                        status_code=code,
                        latency_ms=interval_latency_ms,
                        path="/",
                    )
                )

        state.prev_total = parsed.total_requests
        state.prev_status_counts = parsed.status_counts.copy()
        state.prev_latency_sum_ms = parsed.latency_sum_ms
        state.health_state = (
            TargetHealthState.RECOVERING if was_failing else TargetHealthState.HEALTHY_ACTIVE
        )

        if samples:
            self._evaluate_samples(service_name, samples)

        return state.health_state

    def _evaluate_samples(self, service_name: str, samples: list[TelemetrySample]) -> None:
        """Run DetectionService.evaluate() using a scoped database session."""
        session_factory = get_session_factory()
        db = session_factory()
        try:
            service = DetectionService(db)
            service.evaluate(
                DetectionEvaluateRequest(
                    service_name=service_name,
                    samples=samples,
                )
            )
        finally:
            db.close()
