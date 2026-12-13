"""Complete SmartCare operational schema from the SQLAlchemy metadata.

Revision ID: 0003_complete_smartcare_schema
Revises: 0002_smartcare_extended_operations
"""
from alembic import op
from sqlalchemy import inspect

from app.models import Base


revision = "0003_complete_smartcare_schema"
down_revision = "0002_smartcare_extended_operations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    existing = set(inspector.get_table_names())
    missing = [
        table
        for name, table in Base.metadata.tables.items()
        if name not in existing
    ]
    if missing:
        Base.metadata.create_all(bind=bind, tables=missing)


def downgrade() -> None:
    # This revision completes the schema. Core migrations 0001 and 0002 own
    # their original tables, so a downgrade intentionally leaves the
    # SQLAlchemy-managed operational tables intact.
    pass
