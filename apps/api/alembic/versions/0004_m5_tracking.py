"""M5: watchlist + alerts.

Revision ID: 0004_m5
Revises: 0003_m4
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0004_m5"
down_revision: Union[str, None] = "0003_m4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "watchlist_items",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("symbol", sa.String(32), sa.ForeignKey("companies.symbol"), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.text("1")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("symbol"),
    )
    op.create_index("ix_watchlist_items_symbol", "watchlist_items", ["symbol"])

    op.create_table(
        "alerts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("symbol", sa.String(32), sa.ForeignKey("companies.symbol"), nullable=False),
        sa.Column("rule_id", sa.String(64), nullable=False),
        sa.Column("status", sa.String(16), server_default="open"),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("payload", sa.JSON()),
        sa.Column("claim_ids", sa.JSON()),
        sa.Column("run_id", sa.Uuid(), sa.ForeignKey("analysis_runs.id")),
        sa.Column("fired_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_alerts_symbol", "alerts", ["symbol"])
    op.create_index("ix_alerts_rule_id", "alerts", ["rule_id"])
    op.create_index("ix_alerts_status", "alerts", ["status"])


def downgrade() -> None:
    op.drop_index("ix_alerts_status", table_name="alerts")
    op.drop_index("ix_alerts_rule_id", table_name="alerts")
    op.drop_index("ix_alerts_symbol", table_name="alerts")
    op.drop_table("alerts")
    op.drop_index("ix_watchlist_items_symbol", table_name="watchlist_items")
    op.drop_table("watchlist_items")
