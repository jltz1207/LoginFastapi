"""seed versions table

Revision ID: ba557816c8a3
Revises: 0c7b943cdc4d
Create Date: 2026-12-20 13:25:49.515923

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'ba557816c8a3'
down_revision: Union[str, Sequence[str], None] = '0c7b943cdc4d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


SEED_VERSION = "0.1.0"
SEED_BY = "alembic-seed"


def upgrade() -> None:
    """Insert the initial version row that the healthcheck reads.

    Only when the table is empty, so databases that already have a version row are left as they are.
    """
    op.execute(
        sa.text(
            "INSERT INTO versions (version, created_by) "
            "SELECT :version, :by WHERE NOT EXISTS (SELECT 1 FROM versions)"
        ).bindparams(version=SEED_VERSION, by=SEED_BY)
    )


def downgrade() -> None:
    """Remove only the row inserted by upgrade()."""
    op.execute(
        sa.text("DELETE FROM versions WHERE version = :version AND created_by = :by").bindparams(
            version=SEED_VERSION, by=SEED_BY
        )
    )
