"""Business logic for Incident management."""

import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.exceptions import (
    ConflictException,
    InvalidStateTransitionException,
    NotFoundException,
)
from app.models.incident import Incident, IncidentSeverity, IncidentStatus
from app.repositories.incident_repository import IncidentRepository
from app.schemas.incident import IncidentCreate, IncidentUpdate

ALLOWED_STATUS_TRANSITIONS: dict[IncidentStatus, set[IncidentStatus]] = {
    IncidentStatus.DETECTED: {
        IncidentStatus.INVESTIGATING,
        IncidentStatus.RESOLVED,
        IncidentStatus.FAILED,
    },
    IncidentStatus.INVESTIGATING: {
        IncidentStatus.DIAGNOSED,
        IncidentStatus.RESOLVED,
        IncidentStatus.FAILED,
    },
    IncidentStatus.DIAGNOSED: {
        IncidentStatus.REMEDIATING,
        IncidentStatus.RESOLVED,
        IncidentStatus.FAILED,
    },
    IncidentStatus.REMEDIATING: {IncidentStatus.VERIFYING, IncidentStatus.FAILED},
    IncidentStatus.VERIFYING: {
        IncidentStatus.RESOLVED,
        IncidentStatus.REMEDIATING,
        IncidentStatus.FAILED,
    },
    IncidentStatus.RESOLVED: set(),
    IncidentStatus.FAILED: {IncidentStatus.INVESTIGATING},
}


class IncidentService:
    """Coordinates incident creation, retrieval, listing, and status transitions."""

    def __init__(self, db: Session) -> None:
        self.repository = IncidentRepository(db)

    def create_incident(self, payload: IncidentCreate) -> Incident:
        """Create a new incident, enforcing unique incident_number."""
        existing = self.repository.get_incident_by_number(payload.incident_number)
        if existing is not None:
            raise ConflictException(
                message=f"Incident with number '{payload.incident_number}' already exists."
            )

        incident = Incident(
            incident_number=payload.incident_number,
            title=payload.title,
            description=payload.description,
            service_name=payload.service_name,
            severity=payload.severity,
            status=IncidentStatus.DETECTED,
            source=payload.source,
            error_rate=payload.error_rate,
            affected_requests=payload.affected_requests,
            started_at=payload.started_at,
            detected_at=payload.detected_at,
        )
        return self.repository.create_incident(incident)

    def get_incident(self, incident_id: uuid.UUID) -> Incident:
        """Retrieve an incident by ID or raise NotFoundException."""
        incident = self.repository.get_incident_by_id(incident_id)
        if incident is None:
            raise NotFoundException(message=f"Incident '{incident_id}' not found.")
        return incident

    def list_incidents(
        self,
        *,
        skip: int = 0,
        limit: int = 20,
        severity: IncidentSeverity | None = None,
        status: IncidentStatus | None = None,
        service_name: str | None = None,
    ) -> tuple[list[Incident], int]:
        """List incidents with filtering and pagination."""
        return self.repository.list_incidents(
            skip=skip,
            limit=limit,
            severity=severity,
            status=status,
            service_name=service_name,
        )

    def update_incident_status(self, incident_id: uuid.UUID, payload: IncidentUpdate) -> Incident:
        """Update permitted incident fields and validate status transitions."""
        incident = self.get_incident(incident_id)

        if payload.status is not None and payload.status != incident.status:
            allowed = ALLOWED_STATUS_TRANSITIONS.get(incident.status, set())
            if payload.status not in allowed:
                raise InvalidStateTransitionException(
                    message=(
                        f"Cannot transition incident from '{incident.status.value}' "
                        f"to '{payload.status.value}'."
                    )
                )
            incident.status = payload.status
            if payload.status == IncidentStatus.RESOLVED:
                incident.resolved_at = datetime.now(timezone.utc)

        if payload.title is not None:
            incident.title = payload.title
        if payload.description is not None:
            incident.description = payload.description
        if payload.severity is not None:
            incident.severity = payload.severity
        if payload.error_rate is not None:
            incident.error_rate = payload.error_rate
        if payload.affected_requests is not None:
            incident.affected_requests = payload.affected_requests

        return self.repository.update_incident(incident)
