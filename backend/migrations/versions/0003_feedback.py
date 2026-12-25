"""feedback report for the candidate

Revision ID: 0003
Revises: 0002
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "feedback",
        sa.Column("interview_id", sa.String(length=20), sa.ForeignKey("interviews.id"), primary_key=True),
        sa.Column("content", postgresql.JSONB(), nullable=False),
        sa.Column("shared_at", sa.DateTime(), nullable=True),
        sa.Column("shared_by", sa.String(length=20), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("feedback")
