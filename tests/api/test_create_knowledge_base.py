"""POST /knowledgeBases/create over HTTP, with a fake AsyncSession: validation, duplicates and error detail."""

import uuid
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.api.v1.endpoints import knowledgeBases as kb_endpoint
from app.db.session import get_db
from app.models.asistantKnowledgeBase import KbStatusEnum
from app.services import getCurrentUser


class FakeSession:
    def __init__(self, existing=(), commit_error=None):
        self.added, self.statements = [], []
        self._existing, self._commit_error = list(existing), commit_error

    async def execute(self, stmt):
        self.statements.append(stmt)
        return SimpleNamespace(scalars=lambda: SimpleNamespace(all=lambda: self._existing))

    def add(self, obj):
        self.added.append(obj)

    async def commit(self):
        if self._commit_error:
            raise self._commit_error

    async def refresh(self, obj):
        obj.id, obj.status = uuid.uuid4(), KbStatusEnum.ACTIVE


def _create(db, body):
    user = SimpleNamespace(id=uuid.uuid4(), tenant_id=uuid.uuid4(), username="alice")
    app = FastAPI()
    app.include_router(kb_endpoint.router, prefix="/knowledgeBases")
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[getCurrentUser] = lambda: user
    return TestClient(app).post("/knowledgeBases/create", json=body)


def test_the_trimmed_title_is_checked_stored_and_returned():
    db = FakeSession()

    response = _create(db, {"title": "  退款政策 "})

    assert response.status_code == 200
    assert response.json()["title"] == "退款政策"
    assert [kb.title for kb in db.added] == ["退款政策"]
    assert "退款政策" in db.statements[0].compile().params.values()


@pytest.mark.parametrize("body", [{}, {"title": None}, {"title": ""}, {"title": " \t\n"}])
def test_missing_or_blank_title_is_422(body):
    db = FakeSession()

    assert _create(db, body).status_code == 422
    assert db.statements == [] and db.added == []


def test_duplicate_title_is_409():
    db = FakeSession(existing=[object()])

    response = _create(db, {"title": "FAQ"})

    assert response.status_code == 409
    assert "FAQ" in response.json()["detail"]
    assert db.added == []


@pytest.mark.parametrize(
    "error", [OperationalError("INSERT secret", {}, Exception("db.internal")), RuntimeError("secret")]
)
def test_unexpected_error_is_a_generic_500(error):
    response = _create(FakeSession(commit_error=error), {"title": "FAQ"})

    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}
