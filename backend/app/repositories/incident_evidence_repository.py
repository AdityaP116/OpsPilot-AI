"""Repository for IncidentEvidence database operations."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.incident_evidence import IncidentEvidence


class IncidentEvidenceRepository:
    """Encapsulates append-only SQLAlchemy operations for IncidentEvidence."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def create_evidence(self, evidence: IncidentEvidence) -> IncidentEvidence:
        """Persist a new IncidentEvidence record and return the refreshed instance."""
        self.db.add(evidence)
        self.db.commit()
        self.db.refresh(evidence)
        return evidence

    def list_by_incident(self, incident_id: uuid.UUID) -> list[IncidentEvidence]:
        """List all historical evidence for an incident ordered oldest-first."""
        stmt = (
            select(IncidentEvidence)
            .where(IncidentEvidence.incident_id == incident_id)
            .order_by(IncidentEvidence.created_at.asc())
        )
        return list(self.db.scalars(stmt).all())
