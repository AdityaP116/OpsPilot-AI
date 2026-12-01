"""Repository for RemediationProposal database operations."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.remediation import RemediationProposal


class RemediationRepository:
    """Encapsulates SQLAlchemy queries for RemediationProposal entities."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def create_proposal(self, proposal: RemediationProposal) -> RemediationProposal:
        """Persist a new RemediationProposal and return the refreshed instance."""
        self.db.add(proposal)
        self.db.commit()
        self.db.refresh(proposal)
        return proposal

    def get_proposal(self, proposal_id: uuid.UUID) -> RemediationProposal | None:
        """Retrieve a RemediationProposal by its UUID."""
        stmt = select(RemediationProposal).where(RemediationProposal.id == proposal_id)
        return self.db.scalar(stmt)

    def update_proposal(self, proposal: RemediationProposal) -> RemediationProposal:
        """Commit updates to an existing RemediationProposal."""
        self.db.add(proposal)
        self.db.commit()
        self.db.refresh(proposal)
        return proposal

    def list_by_incident(self, incident_id: uuid.UUID) -> list[RemediationProposal]:
        """List all remediation proposals for an incident ordered newest-first."""
        stmt = (
            select(RemediationProposal)
            .where(RemediationProposal.incident_id == incident_id)
            .order_by(RemediationProposal.created_at.desc())
        )
        return list(self.db.scalars(stmt).all())
