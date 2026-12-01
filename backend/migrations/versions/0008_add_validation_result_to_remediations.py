"""Add validation_result and validated_at to remediation_proposals.

Revision ID: 0008_add_validation_result
Revises: 0007_add_pr_fields
Create Date: 2026-12-01 01:00:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0008_add_validation_result"
down_revision: Union[str, Sequence[str], None] = "0007_add_pr_fields"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add validation_result and validated_at columns."""
    op.add_column("remediation_proposals", sa.Column("validation_result", sa.JSON(), nullable=True))
    op.add_column(
        "remediation_proposals",
        sa.Column("validated_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    """Remove validation_result and validated_at columns."""
    op.drop_column("remediation_proposals", "validated_at")
    op.drop_column("remediation_proposals", "validation_result")
