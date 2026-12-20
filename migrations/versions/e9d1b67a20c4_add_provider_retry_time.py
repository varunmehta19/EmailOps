"""Persist the earliest permitted provider retry time.

Revision ID: e9d1b67a20c4
Revises: d7283e9b1a64
"""

from alembic import op
import sqlalchemy as sa


revision = "e9d1b67a20c4"
down_revision = "d7283e9b1a64"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("processing_logs", sa.Column("retry_not_before", sa.DateTime()))


def downgrade() -> None:
    op.drop_column("processing_logs", "retry_not_before")
