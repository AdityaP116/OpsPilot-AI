"""Scope open-incident uniqueness to (service_name, source).

Revision ID: 0005_unique_open_svc_source
Revises: 0004_unique_open_incident
Create Date: 2026-11-30 01:00:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0005_unique_open_svc_source"
down_revision: Union[str, Sequence[str], None] = "0004_unique_open_incident"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_OPEN_WHERE = sa.text(
    "status IN ('DETECTED', 'INVESTIGATING', 'DIAGNOSED', 'REMEDIATING', 'VERIFYING')"
)


def upgrade() -> None:
    """Replace uq_open_incident_per_service with (service_name, source) partial unique index."""
    op.drop_index("uq_open_incident_per_service", table_name="incidents")
    op.create_index(
        "uq_open_incident_per_service_source",
        "incidents",
        ["service_name", "source"],
        unique=True,
        postgresql_where=_OPEN_WHERE,
        sqlite_where=_OPEN_WHERE,
    )


def downgrade() -> None:
    """Restore uq_open_incident_per_service on (service_name) only."""
    op.drop_index("uq_open_incident_per_service_source", table_name="incidents")
    op.create_index(
        "uq_open_incident_per_service",
        "incidents",
        ["service_name"],
        unique=True,
        postgresql_where=_OPEN_WHERE,
        sqlite_where=_OPEN_WHERE,
    )
