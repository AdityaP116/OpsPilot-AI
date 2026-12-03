"""Async Prometheus telemetry poller for OpsPilot AI (single-instance in-process)."""

import asyncio
import logging
import re
import uuid
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum

import httpx
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.database.session import get_session_factory
from app.models.incident import Incident, IncidentSeverity, IncidentStatus
from app.models.incident_evidence import IncidentEvidence
from app.repositories.incident_evidence_repository import IncidentEvidenceRepository
from app.schemas.detection import DetectionEvaluateRequest, TelemetrySample
from app.schemas.incident import IncidentCreate, IncidentUpdate
from app.services.detection_service import DetectionService, OPEN_STATUSES
from app.services.incident_service import IncidentService

logger = logging.getLogger(__name__)

AVAILABILITY_SOURCE = "availability-monitor"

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
    consecutive_successes: int = 0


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
        failure_threshold: int = 3,
        recovery_threshold: int = 2,
    ) -> None:
        self.targets = {
            name: TargetState(service_name=name, url=url)
            for name, url in targets.items()
        }
        self.interval_seconds = interval_seconds
        self.request_timeout_seconds = request_timeout_seconds
        self.failure_threshold = failure_threshold
        self.recovery_threshold = recovery_threshold
        self._client: httpx.AsyncClient | None = None
        self._tasks: list[asyncio.Task[None]] = []
        self._stop_event = asyncio.Event()

    async def start(self) -> None:
        """Start managed AsyncClient and one polling task per target."""
        if self._tasks:
            logger.warning("TelemetryPoller.start() called while already running.")
            return
        if not self.targets:
            logger.info("TelemetryPoller enabled but no valid targets configured.")
            return
        self._stop_event.clear()
        self._client = httpx.AsyncClient(timeout=self.request_timeout_seconds)
        for name in self.targets:
            task = asyncio.create_task(self._poll_loop(name), name=f"poller-{name}")
            self._tasks.append(task)
        logger.info("TelemetryPoller started for %d target(s).", len(self.targets))

    async def stop(self, timeout_seconds: float = 5.0) -> None:
        """Gracefully cancel polling tasks with a bounded timeout and close AsyncClient."""
        self._stop_event.set()
        for task in self._tasks:
            task.cancel()
        if self._tasks:
            try:
                await asyncio.wait_for(
                    asyncio.gather(*self._tasks, return_exceptions=True),
                    timeout=timeout_seconds,
                )
            except asyncio.TimeoutError:
                logger.warning("Timed out waiting for poller tasks to stop.")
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
        """Scrape one target once, handle availability lifecycle, and evaluate deltas."""
        state = self.targets[service_name]
        assert self._client is not None, "TelemetryPoller.start() must be called first"

        try:
            resp = await self._client.get(state.url)
            resp.raise_for_status()
            parsed = parse_prometheus_metrics(resp.text)
        except httpx.TimeoutException:
            return self._handle_scrape_failure(
                state, TargetHealthState.TIMEOUT, "TIMEOUT", None, "Scrape request timed out"
            )
        except httpx.HTTPStatusError as exc:
            return self._handle_scrape_failure(
                state,
                TargetHealthState.UNREACHABLE,
                "UNREACHABLE",
                exc.response.status_code,
                f"HTTP {exc.response.status_code}",
            )
        except (httpx.ConnectError, httpx.RequestError) as exc:
            return self._handle_scrape_failure(
                state,
                TargetHealthState.UNREACHABLE,
                "UNREACHABLE",
                None,
                type(exc).__name__,
            )
        except ValueError as exc:
            return self._handle_scrape_failure(
                state,
                TargetHealthState.INVALID_METRICS,
                "INVALID_METRICS",
                None,
                str(exc),
            )

        is_recovering = self._handle_scrape_success(state)

        # First scrape or counter/latency reset: re-establish both baselines and skip evaluation
        latency_reset = (
            parsed.latency_sum_ms is not None
            and state.prev_latency_sum_ms is not None
            and parsed.latency_sum_ms < state.prev_latency_sum_ms
        )
        if state.prev_total is None or parsed.total_requests < state.prev_total or latency_reset:
            state.prev_total = parsed.total_requests
            state.prev_status_counts = parsed.status_counts.copy()
            state.prev_latency_sum_ms = parsed.latency_sum_ms
            state.health_state = (
                TargetHealthState.RECOVERING if is_recovering else TargetHealthState.HEALTHY_IDLE
            )
            return state.health_state

        delta_total = parsed.total_requests - state.prev_total
        if delta_total == 0:
            state.health_state = (
                TargetHealthState.RECOVERING if is_recovering else TargetHealthState.HEALTHY_IDLE
            )
            return state.health_state

        # Compute true interval average latency; never silently fall back to cumulative avg
        if parsed.latency_sum_ms is not None and state.prev_latency_sum_ms is not None:
            interval_latency_ms = max(
                0.0, (parsed.latency_sum_ms - state.prev_latency_sum_ms) / delta_total
            )
        else:
            interval_latency_ms = 0.0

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
            TargetHealthState.RECOVERING if is_recovering else TargetHealthState.HEALTHY_ACTIVE
        )

        if samples:
            self._evaluate_samples(service_name, samples)

        return state.health_state

    def _handle_scrape_failure(
        self,
        state: TargetState,
        health_state: TargetHealthState,
        failure_category: str,
        http_status: int | None,
        error_detail: str,
    ) -> TargetHealthState:
        """Track consecutive failures and persist/append availability incident."""
        state.consecutive_successes = 0
        state.consecutive_failures += 1
        state.health_state = health_state
        logger.warning(
            "Target %s scrape failure (%s, count=%d): %s",
            state.service_name,
            failure_category,
            state.consecutive_failures,
            error_detail,
        )
        if state.consecutive_failures >= self.failure_threshold:
            self._persist_availability_failure(
                service_name=state.service_name,
                failure_category=failure_category,
                consecutive_failures=state.consecutive_failures,
                http_status=http_status,
                error_detail=error_detail,
            )
        return state.health_state

    def _handle_scrape_success(self, state: TargetState) -> bool:
        """Track consecutive successes for open availability incident recovery."""
        db = get_session_factory()()
        try:
            open_inc = self._get_open_availability_incident(db, state.service_name)
            if open_inc is None:
                state.consecutive_failures = 0
                state.consecutive_successes = 0
                return False

            next_successes = state.consecutive_successes + 1
            if next_successes < self.recovery_threshold:
                state.consecutive_successes = next_successes
                return True

            IncidentService(db).update_incident_status(
                open_inc.id, IncidentUpdate(status=IncidentStatus.RESOLVED)
            )
            IncidentEvidenceRepository(db).create_evidence(
                IncidentEvidence(
                    incident_id=open_inc.id,
                    service_name=state.service_name,
                    sample_count=0,
                    error_rate_percent=0.0,
                    avg_latency_ms=0.0,
                    telemetry_snapshot={
                        "event": "availability_recovered",
                        "consecutive_successes": next_successes,
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    },
                )
            )
            state.consecutive_failures = 0
            state.consecutive_successes = 0
            return False
        except SQLAlchemyError as exc:
            db.rollback()
            logger.error("Database error during availability recovery for %s: %s", state.service_name, exc)
            return True
        finally:
            db.close()

    def _get_open_availability_incident(
        self, db: Session, service_name: str
    ) -> Incident | None:
        """Return open availability incident for service_name, if any."""
        stmt = (
            select(Incident)
            .where(
                Incident.service_name == service_name,
                Incident.source == AVAILABILITY_SOURCE,
                Incident.status.in_(OPEN_STATUSES),
            )
            .order_by(Incident.created_at.desc())
        )
        return db.scalar(stmt)

    def _persist_availability_failure(
        self,
        *,
        service_name: str,
        failure_category: str,
        consecutive_failures: int,
        http_status: int | None,
        error_detail: str,
    ) -> None:
        """Create one open availability incident per target or append evidence."""
        db = get_session_factory()()
        try:
            now = datetime.now(timezone.utc)
            incident = self._get_open_availability_incident(db, service_name)
            created_incident = False
            if incident is None:
                try:
                    incident = IncidentService(db).create_incident(
                        IncidentCreate(
                            incident_number=f"INC-{uuid.uuid4().hex[:8].upper()}",
                            title=f"Target {service_name} unavailable ({failure_category})",
                            description=f"Consecutive scrape failures: {consecutive_failures}.",
                            service_name=service_name,
                            severity=IncidentSeverity.CRITICAL,
                            source=AVAILABILITY_SOURCE,
                            started_at=now,
                            detected_at=now,
                        )
                    )
                    created_incident = True
                except IntegrityError:
                    db.rollback()
                    incident = self._get_open_availability_incident(db, service_name)

            if incident is not None:
                IncidentEvidenceRepository(db).create_evidence(
                    IncidentEvidence(
                        incident_id=incident.id,
                        service_name=service_name,
                        sample_count=0,
                        error_rate_percent=0.0,
                        avg_latency_ms=0.0,
                        telemetry_snapshot={
                            "event": "availability_failure",
                            "failure_category": failure_category,
                            "consecutive_failures": consecutive_failures,
                            "http_status": http_status,
                            "error_detail": error_detail[:256],
                            "timestamp": now.isoformat(),
                        },
                    )
                )
                if created_incident:
                    from app.services.notifier import schedule_notification

                    schedule_notification(
                        event_type="incident_opened",
                        incident_id=str(incident.id),
                        incident_number=incident.incident_number,
                        service=incident.service_name,
                        severity=str(incident.severity.value if hasattr(incident.severity, "value") else incident.severity),
                        status=str(incident.status.value if hasattr(incident.status, "value") else incident.status),
                    )
        except SQLAlchemyError as exc:
            db.rollback()
            logger.error("Database error persisting availability failure for %s: %s", service_name, exc)
        finally:
            db.close()

    def _evaluate_samples(self, service_name: str, samples: list[TelemetrySample]) -> None:
        """Run DetectionService.evaluate() using a scoped database session."""
        db = get_session_factory()()
        try:
            DetectionService(db).evaluate(
                DetectionEvaluateRequest(service_name=service_name, samples=samples)
            )
        except SQLAlchemyError as exc:
            db.rollback()
            logger.error("Database error during detection evaluation for %s: %s", service_name, exc)
        finally:
            db.close()
