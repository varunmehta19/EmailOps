"""Add personal task metadata, account preferences, and notification state.

Revision ID: d7283e9b1a64
Revises: b8f63a2d901e
"""

from alembic import op
import sqlalchemy as sa


revision = "d7283e9b1a64"
down_revision = "b8f63a2d901e"
branch_labels = None
depends_on = None

_TASK_FLAGS = (
    "deadline_unclear",
    "due_date_locked",
    "explicit_urgency",
    "explicit_non_urgency",
    "needs_review",
)


def upgrade() -> None:
    op.add_column("tasks", sa.Column("notes", sa.Text()))
    op.add_column("tasks", sa.Column("deadline_alternatives", sa.JSON(none_as_null=True)))
    op.add_column("tasks", sa.Column("review_reasons", sa.JSON(none_as_null=True)))
    for name in _TASK_FLAGS:
        op.add_column(
            "tasks", sa.Column(name, sa.Boolean(), nullable=False, server_default=sa.text("0"))
        )

    op.add_column("users", sa.Column("auto_sync_minutes", sa.Integer(), server_default=sa.text("5")))
    for name in ("deadline_reminders_enabled", "overdue_reminders_enabled"):
        op.add_column(
            "users", sa.Column(name, sa.Boolean(), nullable=False, server_default=sa.text("1"))
        )
    op.add_column(
        "users", sa.Column("appearance", sa.String(6), nullable=False, server_default="system")
    )
    op.add_column("users", sa.Column("notification_batch", sa.Date()))
    op.create_check_constraint(
        op.f("ck_users_auto_sync_minutes"), "users", "auto_sync_minutes IN (5, 10, 15, 30, 60)"
    )
    op.create_check_constraint(
        op.f("ck_users_appearance"), "users", "appearance IN ('system', 'light', 'dark')"
    )

    op.add_column("reminders", sa.Column("notification_batch", sa.Date()))
    op.add_column("reminders", sa.Column("read_at", sa.DateTime()))
    op.add_column("reminders", sa.Column("cleared_at", sa.DateTime()))
    op.create_unique_constraint(
        op.f("uq_reminders_task_id_notification_batch"),
        "reminders",
        ["task_id", "notification_batch"],
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("uq_reminders_task_id_notification_batch"), "reminders", type_="unique"
    )
    for name in ("cleared_at", "read_at", "notification_batch"):
        op.drop_column("reminders", name)

    op.drop_constraint(op.f("ck_users_appearance"), "users", type_="check")
    op.drop_constraint(op.f("ck_users_auto_sync_minutes"), "users", type_="check")
    for name in (
        "notification_batch", "appearance", "overdue_reminders_enabled",
        "deadline_reminders_enabled", "auto_sync_minutes",
    ):
        op.drop_column("users", name)

    for name in (*reversed(_TASK_FLAGS), "review_reasons", "deadline_alternatives", "notes"):
        op.drop_column("tasks", name)
