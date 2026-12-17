"""GET /healthcheck over HTTP, with a fake AsyncSession and a real Version row."""

from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.api.v1.api import api_router
from app.db.session import get_db
from app.models import Version

NOW = datetime(2026, 12, 17, tzinfo=timezone.utc)


def _get(version=None, error=None):
    async def execute(stmt):
        if error:
            raise error
        return SimpleNamespace(scalars=lambda: SimpleNamespace(first=lambda: version))

    app = FastAPI()
    app.include_router(api_router)
    app.dependency_overrides[get_db] = lambda: SimpleNamespace(execute=execute)
    return TestClient(app).get("/healthcheck")


@pytest.mark.parametrize("modified_dt, updated_at", [(NOW, "2026-12-17T00:00:00+00:00"), (None, None)])
def test_returns_the_version_without_the_server_ip(monkeypatch, modified_dt, updated_at):
    monkeypatch.setenv("APP_ENV", "test")

    response = _get(Version(id=3, version="1.2.0", created_dt=NOW, modified_dt=modified_dt))

    assert response.status_code == 200
    assert response.json() == {
        "id": 3,
        "version": "1.2.0",
        "created_at": "2026-12-17T00:00:00+00:00",
        "updated_at": updated_at,
        "env": "test",
    }


def test_no_version_row_is_404():
    assert _get(None).status_code == 404


def test_database_error_is_a_generic_500():
    response = _get(error=OperationalError("SELECT secret", {}, Exception("host db.internal down")))

    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}
