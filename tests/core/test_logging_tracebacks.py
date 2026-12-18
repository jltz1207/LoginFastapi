"""logger.exception must not print local variables or bound SQL parameters."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parents[2]

# The secrets are assembled at run time, so a traceback's source lines never contain them.
SCRIPT = """
import sqlalchemy as sa
from app.core.logging import get_logger, setup_logging

setup_logging()
engine = sa.create_engine("sqlite://", hide_parameters=True)

def fail():
    password = "-".join(["local", "secret"])
    with engine.connect() as connection:
        connection.execute(sa.text("SELECT * FROM missing WHERE h = :h"), {"h": "-".join(["sql", "secret"])})

try:
    fail()
except Exception:
    get_logger("test").exception("it.failed")
"""


@pytest.mark.parametrize("log_format", ["console", "json"])
def test_logged_traceback_has_no_locals_or_sql_parameters(tmp_path, log_format):
    # A subprocess, because setup_logging() configures the whole process and only once.
    result = subprocess.run(
        [sys.executable, "-c", SCRIPT],
        cwd=tmp_path,
        env={
            **os.environ,
            "PYTHONPATH": str(REPO_ROOT),
            "PYTHONIOENCODING": "utf-8",
            "LOG_FORMAT": log_format,
            "DATABASE_URL": "postgresql+psycopg://u:p@127.0.0.1:1/none",
            "SECRET_KEY": "k" * 40,
        },
        capture_output=True,
        encoding="utf-8",
        timeout=120,
    )

    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    assert "it.failed" in output and "Traceback" in output and "no such table" in output
    assert "local-secret" not in output
    assert "sql-secret" not in output
