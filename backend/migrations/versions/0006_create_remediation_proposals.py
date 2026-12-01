"""Create remediation_proposals table.

Revision ID: 0006_create_remediation
Revises: 0005_unique_open_svc_source
Create Date: 2026-12-01 00:00:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0006_create_remediation"
down_revision: Union[str, Sequence[str], None] = "0005_unique_open_svc_source"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create remediation_proposals table."""
    op.create_table(
        "remediation_proposals",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("incident_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("investigation_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("target_file", sa.String(length=255), nullable=False),
        sa.Column("patch_diff", sa.Text(), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("model_name", sa.String(length=100), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "PROPOSED",
                "APPROVED",
                "REJECTED",
                "APPLIED",
                "FAILED",
                name="remediationstatus",
                native_enum=False,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["incident_id"], ["incidents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["investigation_id"], ["investigations.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_remediation_proposals_incident_id"),
        "remediation_proposals",
        ["incident_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_remediation_proposals_status"),
        "remediation_proposals",
        ["status"],
        unique=False,
    )


def downgrade() -> None:
    """Drop remediation_proposals table."""
    op.drop_index(op.f("ix_remediation_proposals_status"), table_name="remediation_proposals")
    op.drop_index(op.f("ix_remediation_proposals_incident_id"), table_name="remediation_proposals")
    op.drop_table("remediation_proposals")
