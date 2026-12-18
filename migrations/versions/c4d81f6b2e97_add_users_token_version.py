"""add users.token_version

Revision ID: c4d81f6b2e97
Revises: 7c2e9a41d5b3
Create Date: 2026-12-17

Every JWT carries the token_version it was issued with and is rejected once the column
moves on, so changing the password revokes all older tokens.

Hand-written: autogenerate would also try to drop the LangGraph `checkpoint_*` tables.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c4d81f6b2e97'
down_revision: Union[str, Sequence[str], None] = '7c2e9a41d5b3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        'users',
        sa.Column('token_version', sa.Integer(), nullable=False, server_default='0'),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('users', 'token_version')
