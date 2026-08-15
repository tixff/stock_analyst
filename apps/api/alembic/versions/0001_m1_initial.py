"""M1 initial schema.

Revision ID: 0001_m1
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0001_m1"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "companies",
        sa.Column("symbol", sa.String(32), primary_key=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("exchange", sa.String(16)),
        sa.Column("industry", sa.String(64)),
        sa.Column("list_status", sa.String(16)),
        sa.Column("is_financial", sa.Boolean(), server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP")),
    )
    op.create_table(
        "data_versions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("symbol", sa.String(32), sa.ForeignKey("companies.symbol"), nullable=False),
        sa.Column("as_of", sa.Date(), nullable=False),
        sa.Column("sources", sa.JSON()),
        sa.Column("completeness", sa.JSON()),
        sa.Column("missing_fields", sa.JSON()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP")),
    )
    op.create_index("ix_data_versions_symbol", "data_versions", ["symbol"])
    op.create_table(
        "financial_statements",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("data_version_id", sa.Uuid(), sa.ForeignKey("data_versions.id")),
        sa.Column("fiscal_year", sa.Integer(), nullable=False),
        sa.Column("statement_type", sa.String(32), server_default="consolidated"),
        sa.Column("currency", sa.String(8), server_default="CNY"),
        sa.Column("line_items", sa.JSON()),
        sa.Column("provider", sa.String(32)),
        sa.Column("source_uri", sa.Text()),
        sa.UniqueConstraint("data_version_id", "fiscal_year", name="uq_dv_year"),
    )
    op.create_table(
        "analysis_runs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("symbol", sa.String(32), sa.ForeignKey("companies.symbol")),
        sa.Column("data_version_id", sa.Uuid(), sa.ForeignKey("data_versions.id")),
        sa.Column("assumption_set_id", sa.String(64)),
        sa.Column("status", sa.String(32), server_default="queued"),
        sa.Column("engine_version", sa.String(32), nullable=False),
        sa.Column("steps", sa.JSON()),
        sa.Column("error_code", sa.String(64)),
        sa.Column("error_message", sa.Text()),
        sa.Column("result_payload", sa.JSON()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP")),
    )
    op.create_table(
        "claims",
        sa.Column("id", sa.String(128), primary_key=True),
        sa.Column("run_id", sa.Uuid(), sa.ForeignKey("analysis_runs.id")),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("confidence", sa.String(32), nullable=False),
        sa.Column("section", sa.String(64), server_default="financials"),
        sa.Column("dashboard_slot", sa.String(64)),
        sa.Column("evidence_ids", sa.JSON()),
        sa.Column("calc_trace", sa.JSON()),
        sa.Column("metric_id", sa.String(64)),
    )
    op.create_table(
        "evidences",
        sa.Column("id", sa.String(128), primary_key=True),
        sa.Column("run_id", sa.Uuid(), sa.ForeignKey("analysis_runs.id")),
        sa.Column("data_version_id", sa.Uuid(), sa.ForeignKey("data_versions.id")),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("payload", sa.JSON()),
        sa.Column("source_uri", sa.Text()),
        sa.Column("provider", sa.String(32)),
        sa.Column("page", sa.Integer()),
    )


def downgrade() -> None:
    op.drop_table("evidences")
    op.drop_table("claims")
    op.drop_table("analysis_runs")
    op.drop_table("financial_statements")
    op.drop_index("ix_data_versions_symbol", table_name="data_versions")
    op.drop_table("data_versions")
    op.drop_table("companies")
