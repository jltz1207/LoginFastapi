"""merge token_version and messages unique heads

Revision ID: d900988d67ef
Revises: c4d81f6b2e97, e5a83c1f9d27
Create Date: 2026-12-20 00:48:40.058782

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd900988d67ef'
down_revision: Union[str, Sequence[str], None] = ('c4d81f6b2e97', 'e5a83c1f9d27')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
