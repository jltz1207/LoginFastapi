"""app/db/session.py: bound SQL parameters must never reach the log or an error message."""

import importlib.util
import logging
from pathlib import Path

import pytest
import sqlalchemy
import sqlalchemy.ext.asyncio
from sqlalchemy import text

from app.core.config import Settings, settings

SESSION_FILE = Path(__file__).parents[2] / "app" / "db" / "session.py"
SECRET = "s3cret-password-hash"


def _app_engine(monkeypatch, echo):
    """A sync SQLite engine built with exactly the options session.py gives its own engine.

    The file is loaded under another name, so the real app.db.session (and its Base) is untouched.
    """

    def fake_create_async_engine(url, **options):
        return sqlalchemy.create_engine("sqlite://", **options)

    monkeypatch.setattr(settings, "SQL_ECHO", echo)
    monkeypatch.setattr(sqlalchemy.ext.asyncio, "create_async_engine", fake_create_async_engine)
    spec = importlib.util.spec_from_file_location("session_under_test", SESSION_FILE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.engine


def test_sql_echo_is_off_by_default():
    assert Settings.model_fields["SQL_ECHO"].default is False


def test_echo_logs_the_statement_but_not_the_parameters(monkeypatch, caplog):
    engine = _app_engine(monkeypatch, echo=True)

    with caplog.at_level(logging.DEBUG), engine.connect() as connection:
        connection.execute(text("SELECT :password_hash"), {"password_hash": SECRET})

    assert "SELECT ?" in caplog.text
    assert SECRET not in caplog.text


def test_no_sql_is_logged_when_echo_is_off(monkeypatch, caplog):
    engine = _app_engine(monkeypatch, echo=False)

    with caplog.at_level(logging.INFO), engine.connect() as connection:
        connection.execute(text("SELECT :password_hash"), {"password_hash": SECRET})

    assert "SELECT" not in caplog.text


def test_database_errors_do_not_carry_the_parameters(monkeypatch):
    engine = _app_engine(monkeypatch, echo=False)

    with engine.connect() as connection, pytest.raises(sqlalchemy.exc.OperationalError) as exc_info:
        connection.execute(text("SELECT * FROM missing WHERE h = :password_hash"), {"password_hash": SECRET})

    assert SECRET not in str(exc_info.value)
