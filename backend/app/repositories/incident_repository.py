"""Repository for Incident database operations."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.incident import Incident, IncidentSeverity, IncidentStatus


class IncidentRepository:
    """Encapsulates SQLAlchemy queries for Incident entities."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def create_incident(self, incident: Incident) -> Incident:
        """Persist a new Incident and return the refreshed instance."""
        self.db.add(incident)
        self.db.commit()
        self.db.refresh(incident)
        return incident

    def get_incident_by_id(self, incident_id: uuid.UUID) -> Incident | None:
        """Retrieve an Incident by its UUID primary key."""
        stmt = select(Incident).where(Incident.id == incident_id)
        return self.db.scalar(stmt)

    def get_incident_by_number(self, incident_number: str) -> Incident | None:
        """Retrieve an Incident by its unique human-readable incident_number."""
        stmt = select(Incident).where(Incident.incident_number == incident_number)
        return self.db.scalar(stmt)

    def list_incidents(
        self,
        *,
        skip: int = 0,
        limit: int = 20,
        severity: IncidentSeverity | None = None,
        status: IncidentStatus | None = None,
        service_name: str | None = None,
    ) -> tuple[list[Incident], int]:
        """List incidents with optional filters, pagination, and newest-first ordering."""
        filters = []
        if severity is not None:
            filters.append(Incident.severity == severity)
        if status is not None:
            filters.append(Incident.status == status)
        if service_name is not None:
            filters.append(Incident.service_name == service_name)

        count_stmt = select(func.count()).select_from(Incident)
        if filters:
            count_stmt = count_stmt.where(*filters)
        total = self.db.scalar(count_stmt) or 0

        stmt = select(Incident)
        if filters:
            stmt = stmt.where(*filters)
        stmt = stmt.order_by(Incident.created_at.desc()).offset(skip).limit(limit)

        items = list(self.db.scalars(stmt).all())
        return items, total

    def update_incident(self, incident: Incident) -> Incident:
        """Commit updates to an existing Incident and return the refreshed instance."""
        self.db.add(incident)
        self.db.commit()
        self.db.refresh(incident)
        return incident
