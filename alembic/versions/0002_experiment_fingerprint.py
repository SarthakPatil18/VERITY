"""Unique experiment fingerprint.

A repeated configuration is rejected by the database as well as by the
application check. Failed runs clear the value so a later attempt can insert.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002_experiment_fingerprint"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("experiments", sa.Column("run_fingerprint", sa.String(64), nullable=True))
    op.create_index(
        "uq_experiments_run_fingerprint",
        "experiments",
        ["run_fingerprint"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("uq_experiments_run_fingerprint", table_name="experiments")
    op.drop_column("experiments", "run_fingerprint")
