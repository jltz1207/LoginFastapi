"""Safety guard and event loop helper shared by the PostgreSQL integration tests."""

from __future__ import annotations

import asyncio
import re
from collections.abc import Coroutine
from typing import Any, TypeVar

T = TypeVar("T")

# "test" must start a word: `asistai_test` and `testdb` pass, `latest` does not.
_TEST_DATABASE_NAME = re.compile(r"(?:^|[^a-z])test", re.IGNORECASE)


class UnsafeDatabaseError(RuntimeError):
    """The target database does not look like a throwaway test database."""


def ensure_test_database(name: str | None) -> None:
    """Refuse any database whose name does not contain `test`: these tests delete data."""
    if not name or not _TEST_DATABASE_NAME.search(name):
        raise UnsafeDatabaseError(
            f"refusing to run integration tests on database {name!r}: its name must contain the word 'test'"
        )


def run_async(coro: Coroutine[Any, Any, T]) -> T:
    """Run on a SelectorEventLoop: async psycopg rejects the Windows default loop (see run.py)."""
    return asyncio.run(coro, loop_factory=asyncio.SelectorEventLoop)
