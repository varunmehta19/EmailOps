"""Add email preprocessing metadata.

Revision ID: b8f63a2d901e
Revises: 16009c067804
"""

from alembic import op
import sqlalchemy as sa


revision = "b8f63a2d901e"
down_revision = "16009c067804"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add attachment metadata and classification flags."""

    op.add_column(
        "emails",
        sa.Column(
            "has_attachments",
            sa.Boolean(),
            nullable=True,
        ),
    )

    op.add_column(
        "emails",
        sa.Column(
            "classification_flags",
            sa.JSON(none_as_null=True),
            nullable=True,
        ),
    )


def downgrade() -> None:
    """Remove email preprocessing metadata."""

    op.drop_column("emails", "classification_flags")
    op.drop_column("emails", "has_attachments")