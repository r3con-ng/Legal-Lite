"""Record private Blob cleanup that must survive process interruption.

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "pending_blob_deletions",
        sa.Column("path", sa.String(200), primary_key=True),
        sa.Column("retry_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_pending_blob_deletions_retry_at", "pending_blob_deletions", ["retry_at"])


def downgrade() -> None:
    op.drop_table("pending_blob_deletions")
