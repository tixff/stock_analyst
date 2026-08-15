"""M2: add market_snapshots.

Revision ID: 0002_m2
Revises: 0001_m1
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002_m2"
down_revision: Union[str, None] = "0001_m1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "market_snapshots",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("data_version_id", sa.Uuid(), sa.ForeignKey("data_versions.id"), nullable=False),
        sa.Column("as_of", sa.Date(), nullable=False),
        sa.Column("close", sa.Float()),
        sa.Column("pe_ttm", sa.Float()),
        sa.Column("pb", sa.Float()),
        sa.Column("eps", sa.Float()),
        sa.Column("bps", sa.Float()),
        sa.Column("market_cap", sa.Float()),
        sa.Column("total_shares", sa.Float()),
        sa.Column("pe_history", sa.JSON()),
        sa.Column("pb_history", sa.JSON()),
        sa.Column("provider", sa.String(32)),
        sa.Column("payload", sa.JSON()),
        sa.UniqueConstraint("data_version_id"),
    )
    op.create_index("ix_market_snapshots_data_version_id", "market_snapshots", ["data_version_id"])


def downgrade() -> None:
    op.drop_index("ix_market_snapshots_data_version_id", table_name="market_snapshots")
    op.drop_table("market_snapshots")
