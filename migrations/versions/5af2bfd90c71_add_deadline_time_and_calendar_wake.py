"""Add optional IST deadline time and durable calendar wake signals."""

from alembic import op
import sqlalchemy as sa

revision = "5af2bfd90c71"
down_revision = "37e5270916ee"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("tasks", sa.Column("due_time", sa.Time()))
    op.add_column("calendar_settings", sa.Column("change_version", sa.BigInteger(), server_default="0", nullable=False))
    op.add_column("calendar_settings", sa.Column("last_synced_at", sa.DateTime()))


def downgrade() -> None:
    op.drop_column("calendar_settings", "last_synced_at")
    op.drop_column("calendar_settings", "change_version")
    op.drop_column("tasks", "due_time")
