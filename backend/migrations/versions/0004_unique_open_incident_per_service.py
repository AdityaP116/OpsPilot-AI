"""Add partial unique index for open incidents per service.

Revision ID: 0004_unique_open_incident
Revises: 0003_create_incident_evidence
Create Date: 2026-11-30 00:30:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0004_unique_open_incident"
down_revision: Union[str, Sequence[str], None] = "0003_create_incident_evidence"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create partial unique index ensuring at most one open incident per service."""
    op.create_index(
        "uq_open_incident_per_service",
        "incidents",
        ["service_name"],
        unique=True,
        postgresql_where=sa.text(
            "status IN ('DETECTED', 'INVESTIGATING', 'DIAGNOSED', 'REMEDIATING', 'VERIFYING')"
        ),
    )


def downgrade() -> None:
    """Drop partial unique index."""
    op.drop_index("uq_open_incident_per_service", table_name="incidents")
