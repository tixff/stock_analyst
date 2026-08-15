"""V2.0: document extract columns.

Revision ID: 0006_v2
Revises: 0005_v11
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0006_v2"
down_revision: Union[str, None] = "0005_v11"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("documents", sa.Column("storage_uri", sa.Text(), nullable=True))
    op.add_column("documents", sa.Column("text_preview", sa.Text(), nullable=True))
    op.add_column("documents", sa.Column("page_count", sa.Integer(), nullable=True))
    op.add_column("documents", sa.Column("extract_status", sa.String(length=16), nullable=True))


def downgrade() -> None:
    op.drop_column("documents", "extract_status")
    op.drop_column("documents", "page_count")
    op.drop_column("documents", "text_preview")
    op.drop_column("documents", "storage_uri")
