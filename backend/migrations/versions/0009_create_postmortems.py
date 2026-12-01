"""Create postmortems table.

Revision ID: 0009_create_postmortems
Revises: 0008_add_validation_result
Create Date: 2026-12-01 01:30:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0009_create_postmortems"
down_revision: Union[str, Sequence[str], None] = "0008_add_validation_result"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create postmortems table."""
    op.create_table(
        "postmortems",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("incident_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("markdown", sa.Text(), nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["incident_id"], ["incidents.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_postmortems_incident_id"), "postmortems", ["incident_id"], unique=True)


def downgrade() -> None:
    """Drop postmortems table."""
    op.drop_index(op.f("ix_postmortems_incident_id"), table_name="postmortems")
    op.drop_table("postmortems")
