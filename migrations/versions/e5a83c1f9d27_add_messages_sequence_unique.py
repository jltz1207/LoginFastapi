"""make AsistantMessages.sequence_number unique per thread

Revision ID: e5a83c1f9d27
Revises: 7c2e9a41d5b3
Create Date: 2026-12-17

`POST /chat` numbers messages as max + 1, so two questions answered at the same time could
store the same `sequence_number`. The endpoint now retries when this constraint rejects a
number (`_save_turn` in app/api/v1/endpoints/chats.py).

Existing duplicates are renumbered first. Only threads (user_id, knowledge_base_id) that
contain a duplicate are touched, and those are renumbered as a whole, 1..n:

- Both messages of a turn were saved in one transaction, so they share `created_dt`. That
  keeps a question next to its answer: duplicates Q1=1 A1=2 Q2=1 A2=2 become Q1 A1 Q2 A2.
- Turns are ordered by their lowest old number, then by `created_dt`; messages inside a turn
  by their old number, then by `id`. The result depends only on stored data.
- A row without `created_dt` counts as a turn of its own.
- Soft-deleted rows are included, because the constraint covers them too.

The table is locked against writes, so no new duplicate appears before the constraint exists.
Downgrade drops the constraint; the old duplicate numbers are not restored.

Hand-written: autogenerate would also try to drop the LangGraph `checkpoint_*` tables
and rewrite the native ENUMs (see plans/finished/tenant-id-fixes-20261014.md).
"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'e5a83c1f9d27'
down_revision: Union[str, Sequence[str], None] = '7c2e9a41d5b3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

CONSTRAINT_NAME = 'uq_AsistantMessages_user_id_knowledge_base_id_sequence_number'

LOCK_SQL = 'LOCK TABLE "AsistantMessages" IN SHARE ROW EXCLUSIVE MODE'

RENUMBER_SQL = """
WITH messages AS (
    SELECT
        id, user_id, knowledge_base_id, sequence_number, created_dt,
        CASE
            WHEN created_dt IS NULL THEN sequence_number
            ELSE MIN(sequence_number) OVER (PARTITION BY user_id, knowledge_base_id, created_dt)
        END AS turn_start
    FROM "AsistantMessages"
    WHERE (user_id, knowledge_base_id) IN (
        SELECT user_id, knowledge_base_id
        FROM "AsistantMessages"
        GROUP BY user_id, knowledge_base_id, sequence_number
        HAVING COUNT(*) > 1
    )
),
renumbered AS (
    SELECT
        id,
        ROW_NUMBER() OVER (
            PARTITION BY user_id, knowledge_base_id
            ORDER BY turn_start, created_dt, sequence_number, id
        ) AS new_number
    FROM messages
)
UPDATE "AsistantMessages" AS target
SET sequence_number = renumbered.new_number
FROM renumbered
WHERE target.id = renumbered.id
  AND target.sequence_number <> renumbered.new_number
"""


def upgrade() -> None:
    """Upgrade schema."""
    op.execute(LOCK_SQL)
    op.execute(RENUMBER_SQL)
    op.create_unique_constraint(
        CONSTRAINT_NAME, 'AsistantMessages', ['user_id', 'knowledge_base_id', 'sequence_number']
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(CONSTRAINT_NAME, 'AsistantMessages', type_='unique')
