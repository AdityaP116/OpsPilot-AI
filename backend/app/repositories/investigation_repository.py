"""Repository for Investigation database operations."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.investigation import Investigation


class InvestigationRepository:
    """Encapsulates SQLAlchemy queries for Investigation entities."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def create_investigation(self, investigation: Investigation) -> Investigation:
        """Persist a new Investigation and return the refreshed instance."""
        self.db.add(investigation)
        self.db.commit()
        self.db.refresh(investigation)
        return investigation

    def list_by_incident(self, incident_id: uuid.UUID) -> list[Investigation]:
        """List all investigations for an incident ordered newest-first."""
        stmt = (
            select(Investigation)
            .where(Investigation.incident_id == incident_id)
            .order_by(Investigation.created_at.desc())
        )
        return list(self.db.scalars(stmt).all())
