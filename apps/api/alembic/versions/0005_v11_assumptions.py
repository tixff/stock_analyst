"""V1.1: assumption_sets + dcf_assumption_set_id on runs.

Revision ID: 0005_v11
Revises: 0004_m5
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0005_v11"
down_revision: Union[str, None] = "0004_m5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "assumption_sets",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("label", sa.String(128), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("notes", sa.Text()),
        sa.Column("payload", sa.JSON()),
        sa.Column("readonly", sa.Boolean(), server_default=sa.text("0")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.add_column("analysis_runs", sa.Column("dcf_assumption_set_id", sa.String(64), nullable=True))


def downgrade() -> None:
    op.drop_column("analysis_runs", "dcf_assumption_set_id")
    op.drop_table("assumption_sets")
