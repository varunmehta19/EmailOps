"""Persist Outlook calendar settings and event reconciliation state."""

from alembic import op
import sqlalchemy as sa


revision = "37e5270916ee"
down_revision = "e9d1b67a20c4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "calendar_settings",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("namespace", sa.String(32), nullable=False, unique=True),
        sa.Column("enabled", sa.Boolean()),
        sa.Column("connection", sa.String(24), server_default="authorization_required", nullable=False),
        sa.Column("failures", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("retry_at", sa.DateTime()),
    )
    op.create_table(
        "calendar_events",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("calendar_settings.user_id"), primary_key=True),
        sa.Column("task_id", sa.Integer(), primary_key=True),
        sa.Column("transaction_id", sa.String(36), nullable=False, unique=True),
        sa.Column("event_id", sa.String(1024, collation="utf8mb4_bin")),
        sa.Column("create_attempted_at", sa.DateTime()),
        sa.Column("absence_observed_at", sa.DateTime()),
        sa.Column("applied", sa.String(64)),
        sa.Column("failed", sa.Boolean(), server_default=sa.text("0"), nullable=False),
        sa.Column("retry_at", sa.DateTime()),
    )


def downgrade() -> None:
    op.drop_table("calendar_events")
    op.drop_table("calendar_settings")
