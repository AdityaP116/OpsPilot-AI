"""Create investigations table.

Revision ID: 0002_create_investigations
Revises: 0001_create_incidents
Create Date: 2026-11-29 00:10:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0002_create_investigations"
down_revision: Union[str, Sequence[str], None] = "0001_create_incidents"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create the investigations table and indexes."""
    op.create_table(
        "investigations",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("incident_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("model_name", sa.String(length=100), nullable=False),
        sa.Column("root_cause_summary", sa.Text(), nullable=False),
        sa.Column("suggested_remediation", sa.Text(), nullable=False),
        sa.Column("confidence_score", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["incident_id"], ["incidents.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_investigations_incident_id"), "investigations", ["incident_id"], unique=False)
    op.create_index(op.f("ix_investigations_created_at"), "investigations", ["created_at"], unique=False)


def downgrade() -> None:
    """Drop the investigations table and indexes."""
    op.drop_index(op.f("ix_investigations_created_at"), table_name="investigations")
    op.drop_index(op.f("ix_investigations_incident_id"), table_name="investigations")
    op.drop_table("investigations")
