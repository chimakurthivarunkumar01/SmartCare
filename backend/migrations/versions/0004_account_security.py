"""Add persistent account lockout and session revocation controls.

Revision ID: 0004_account_security
Revises: 0003_complete_smartcare_schema
"""
from alembic import op
import sqlalchemy as sa


revision = "0004_account_security"
down_revision = "0003_complete_smartcare_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("failed_login_count", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "users",
        sa.Column("lockout_until", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "users",
        sa.Column("session_version", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_column("users", "session_version")
    op.drop_column("users", "lockout_until")
    op.drop_column("users", "failed_login_count")
