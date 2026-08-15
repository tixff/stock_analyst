"""M4: industry_code on companies + documents table.

Revision ID: 0003_m4
Revises: 0002_m2
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003_m4"
down_revision: Union[str, None] = "0002_m2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("companies", sa.Column("industry_code", sa.String(length=64), nullable=True))
    op.create_index("ix_companies_industry_code", "companies", ["industry_code"])
    op.create_table(
        "documents",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("symbol", sa.String(32), sa.ForeignKey("companies.symbol"), nullable=False),
        sa.Column("doc_type", sa.String(32), nullable=False),
        sa.Column("title", sa.String(512), nullable=False),
        sa.Column("source_uri", sa.Text()),
        sa.Column("as_of", sa.Date()),
        sa.Column("content_hash", sa.String(64)),
        sa.Column("excerpt", sa.Text()),
        sa.Column("provider", sa.String(32)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_documents_symbol", "documents", ["symbol"])


def downgrade() -> None:
    op.drop_index("ix_documents_symbol", table_name="documents")
    op.drop_table("documents")
    op.drop_index("ix_companies_industry_code", table_name="companies")
    op.drop_column("companies", "industry_code")
