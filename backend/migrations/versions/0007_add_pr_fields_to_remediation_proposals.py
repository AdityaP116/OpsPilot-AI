"""Add PR tracking fields to remediation_proposals.

Revision ID: 0007_add_pr_fields
Revises: 0006_create_remediation
Create Date: 2026-12-01 00:30:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0007_add_pr_fields"
down_revision: Union[str, Sequence[str], None] = "0006_create_remediation"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add pr_url, pr_number, and branch_name columns."""
    op.add_column("remediation_proposals", sa.Column("pr_url", sa.String(length=500), nullable=True))
    op.add_column("remediation_proposals", sa.Column("pr_number", sa.Integer(), nullable=True))
    op.add_column("remediation_proposals", sa.Column("branch_name", sa.String(length=120), nullable=True))


def downgrade() -> None:
    """Remove PR tracking columns."""
    op.drop_column("remediation_proposals", "branch_name")
    op.drop_column("remediation_proposals", "pr_number")
    op.drop_column("remediation_proposals", "pr_url")
