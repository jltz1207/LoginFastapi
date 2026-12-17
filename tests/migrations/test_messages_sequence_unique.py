"""The renumbering step of migration e5a83c1f9d27, run on SQLite (same SQL, no PostgreSQL).

The lock and the constraint itself are PostgreSQL-only and are not covered here.
"""

import importlib.util
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

from app.models.asistantMessage import AsistantMessage

PATH = Path(__file__).parents[2] / "migrations/versions/e5a83c1f9d27_add_messages_sequence_unique.py"
spec = importlib.util.spec_from_file_location("messages_sequence_unique", PATH)
migration = importlib.util.module_from_spec(spec)
spec.loader.exec_module(migration)


def renumber(rows, times=1):
    """`rows`: (id, thread, sequence_number, created_dt). Returns {thread: [(number, id), ...]}."""
    with create_engine("sqlite://").begin() as conn:
        conn.execute(
            text(
                'CREATE TABLE "AsistantMessages" '
                "(id TEXT, user_id TEXT, knowledge_base_id TEXT, sequence_number INT, created_dt TEXT)"
            )
        )
        for id_, thread, number, created in rows:
            conn.execute(
                text('INSERT INTO "AsistantMessages" VALUES (:i, :u, :k, :n, :c)'),
                {"i": id_, "u": thread[0], "k": thread[1], "n": number, "c": created},
            )
        for _ in range(times):
            conn.execute(text(migration.RENUMBER_SQL))
        stored = conn.execute(
            text('SELECT user_id, knowledge_base_id, sequence_number, id FROM "AsistantMessages" ORDER BY 1, 2, 3, 4')
        ).all()
    threads = {}
    for user, kb, number, id_ in stored:
        threads.setdefault((user, kb), []).append((number, id_))
    return threads


T = ("u1", "kb1")
DUPLICATED = [
    ("q0", T, 1, "10:00"), ("a0", T, 2, "10:00"),
    ("z-q1", T, 3, "10:01"), ("z-a1", T, 4, "10:01"),
    ("b-q2", T, 3, "10:02"), ("b-a2", T, 4, "10:02"),
    ("q3", T, 5, "10:03"), ("a3", T, 6, "10:03"),
]


@pytest.mark.parametrize("rows", [DUPLICATED, DUPLICATED[::-1]])
@pytest.mark.parametrize("times", [1, 2])
def test_duplicates_become_consecutive_and_turns_stay_together(rows, times):
    ids = ["q0", "a0", "z-q1", "z-a1", "b-q2", "b-a2", "q3", "a3"]

    assert renumber(rows, times)[T] == list(enumerate(ids, start=1))


def test_threads_without_duplicates_are_not_touched():
    same_user, same_kb = ("u1", "kb2"), ("u2", "kb1")
    others = [("x", same_user, 3, "09:00"), ("y", same_user, 7, "08:00"), ("w", same_kb, 1, "09:00")]

    result = renumber(DUPLICATED + others)

    assert result[same_user] == [(3, "x"), (7, "y")]
    assert result[same_kb] == [(1, "w")]


def test_rows_without_created_dt_keep_their_place():
    rows = [("a", T, 1, None), ("b", T, 2, "10:00"), ("c", T, 2, "10:01"), ("d", T, 3, None)]

    assert renumber(rows)[T] == [(1, "a"), (2, "b"), (3, "c"), (4, "d")]


def test_constraint_matches_the_model():
    (constraint,) = [c for c in AsistantMessage.__table__.constraints if c.name == migration.CONSTRAINT_NAME]

    assert [c.name for c in constraint.columns] == ["user_id", "knowledge_base_id", "sequence_number"]
