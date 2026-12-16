"""Track dispatch and reconciliation of usage reservations."""

import sqlalchemy as sa

from alembic import op

revision = "e5cb3cb04088"
down_revision = "b7128810c002"


def upgrade():
    op.add_column("usage_records", sa.Column("dispatched_at", sa.DateTime()))
    op.add_column("usage_records", sa.Column("reconciliation_reason", sa.String(40)))
    op.create_index(
        "ix_usage_records_pending_recovery",
        "usage_records",
        ["tenant_id", "created_at"],
        postgresql_where=sa.text("status = 'reserved'"),
    )


def downgrade():
    op.drop_index("ix_usage_records_pending_recovery", table_name="usage_records")
    op.drop_column("usage_records", "reconciliation_reason")
    op.drop_column("usage_records", "dispatched_at")
