"""interviewer-written problems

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
    op.add_column("problems", sa.Column("created_by", sa.String(length=20), nullable=True))
    op.add_column("problems", sa.Column("ready", sa.Boolean(), server_default="true", nullable=False))
    op.add_column("problems", sa.Column("check_submission_id", sa.BigInteger(), nullable=True))
    op.create_foreign_key("fk_problems_created_by", "problems", "users", ["created_by"], ["id"])


def downgrade() -> None:
    op.drop_constraint("fk_problems_created_by", "problems", type_="foreignkey")
    op.drop_column("problems", "check_submission_id")
    op.drop_column("problems", "ready")
    op.drop_column("problems", "created_by")
