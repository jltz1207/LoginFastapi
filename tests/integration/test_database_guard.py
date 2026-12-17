"""The guard that keeps the integration tests off a real database. Needs no database itself."""

import pytest
from integration_database import UnsafeDatabaseError, ensure_test_database


@pytest.mark.parametrize("name", ["test", "testdb", "asistai_test", "AsistAi-Test", "asistai_test_2"])
def test_accepts_test_databases(name):
    ensure_test_database(name)


@pytest.mark.parametrize("name", [None, "", "AsistAi", "postgres", "latest", "contest_prod"])
def test_refuses_other_databases(name):
    with pytest.raises(UnsafeDatabaseError):
        ensure_test_database(name)
