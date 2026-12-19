"""convert native enums to varchar with check and drop ix_documents_status

The init migration created these four columns as PostgreSQL native ENUM types.
Commit 8f0d072 changed the models to native_enum=False (VARCHAR(50) + CHECK
constraint) without a migration, so `alembic check` reported a type change on each.

The init migration also created a single-column ix_documents_status. 7c2e9a41d5b3
replaced it with ix_documents_status_created_dt in the model but never dropped it.

Revision ID: 0c7b943cdc4d
Revises: d900988d67ef
Create Date: 2026-12-20 01:06:18.018818

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0c7b943cdc4d'
down_revision: Union[str, Sequence[str], None] = 'd900988d67ef'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# (table, column, enum / constraint name, values, server default). The constraint name
# is the Enum's name, as SQLAlchemy names it (same as tenants.status -> 'tenantstatus').
ENUM_COLUMNS = [
    ("AsistantKnowledgeBases", "status", "kbstatusenum", ("ACTIVE", "ARCHIVED", "DELETED"), "ACTIVE"),
    ("AsistantMessages", "role", "roleenum", ("USER", "AI", "SYSTEM"), "USER"),
    ("AsistantMessages", "status", "msgstatusenum", ("SENT", "STREAMING", "FAILED"), "SENT"),
    ("documents", "status", "ingestionstatus", ("PENDING", "PROCESSING", "INDEXED", "FAILED"), "PENDING"),
]


def _check_sql(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def upgrade() -> None:
    """Upgrade schema."""
    for table, column, name, values, default in ENUM_COLUMNS:
        op.alter_column(
            table,
            column,
            existing_type=sa.Enum(*values, name=name),
            type_=sa.String(length=50),
            existing_nullable=False,
            postgresql_using=f"{column}::text",
        )
        op.create_check_constraint(name, table, _check_sql(column, values))
        op.alter_column(table, column, server_default=default)
    for _, _, name, _, _ in ENUM_COLUMNS:
        op.execute(f"DROP TYPE IF EXISTS {name}")

    op.drop_index("ix_documents_status", table_name="documents")


def downgrade() -> None:
    """Downgrade schema."""
    op.create_index("ix_documents_status", "documents", ["status"], unique=False)

    for table, column, name, values, _ in ENUM_COLUMNS:
        enum_type = sa.Enum(*values, name=name, create_type=False)
        op.execute(f"CREATE TYPE {name} AS ENUM ({', '.join(repr(v) for v in values)})")
        op.alter_column(table, column, server_default=None)
        op.drop_constraint(name, table, type_="check")
        op.alter_column(
            table,
            column,
            existing_type=sa.String(length=50),
            type_=enum_type,
            existing_nullable=False,
            postgresql_using=f"{column}::{name}",
        )
