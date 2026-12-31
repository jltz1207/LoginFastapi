"""Account endpoints driven end to end: real router, real SQL, real JWT and bcrypt.

The database is an in-memory SQLite behind an `AsyncEngine`. A sync driver would hide
`MissingGreenlet`, so every statement awaits through SQLAlchemy's greenlet bridge, which
fails outside of it just like a real async driver. Sessions come from the app's own
`AsyncSessionLocal`, so its options are under test as well.
"""

import asyncio
import sqlite3
import sys
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace

import bcrypt
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select, update
from sqlalchemy.ext.asyncio import AsyncEngine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from sqlalchemy.util import await_only

from app.api.v1.endpoints import users as users_endpoint
from app.db.session import AsyncSessionLocal, Base, get_db
from app.models import Tenant, User
from app.models.tenant import TenantStatus
from app.services.jwtService import jwtService

PASSWORD = "correct horse"


def _create_tables(engine) -> None:
    tables = [Tenant.__table__, User.__table__]
    columns = [column for table in tables for column in table.columns]
    server_defaults = [column.server_default for column in columns]
    try:
        for column in columns:
            column.server_default = None  # gen_random_uuid() does not exist in SQLite
        Base.metadata.create_all(engine, tables=tables)
    finally:
        for column, server_default in zip(columns, server_defaults):
            column.server_default = server_default


class Api:
    """HTTP client plus direct database access for arranging and checking state."""

    def __init__(self, client: TestClient, engine):
        self.client = client
        self.engine = engine

    def add_tenant(self, slug: str) -> uuid.UUID:
        tenant = Tenant(id=uuid.uuid4(), name=slug, slug=slug, status=TenantStatus.ACTIVE)
        with Session(self.engine) as db:
            db.add(tenant)
            db.commit()
            return tenant.id

    def add_user(self, tenant_id: uuid.UUID, name: str) -> uuid.UUID:
        user = User(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            email=f"{name}@example.com",
            username=name,
            first_name="First",
            last_name="Last",
            hashed_password=bcrypt.hashpw(PASSWORD.encode(), bcrypt.gensalt(4)).decode(),
        )
        with Session(self.engine) as db:
            db.add(user)
            db.commit()
            return user.id

    def get_user(self, user_id: uuid.UUID) -> User:
        with Session(self.engine) as db:
            return db.scalars(select(User).where(User.id == user_id)).one()

    def set_user(self, user_id: uuid.UUID, **values) -> None:
        with Session(self.engine) as db:
            db.execute(update(User).where(User.id == user_id).values(**values))
            db.commit()

    def post(self, path: str, body: dict, token: str | None = None):
        return self.client.post(f"/users{path}", json=body, headers=self._headers(token))

    def get(self, path: str, token: str | None = None):
        return self.client.get(f"/users{path}", headers=self._headers(token))

    def login(self, name: str, password: str = PASSWORD):
        return self.post("/login", {"email": f"{name}@example.com", "password": password})

    def token(self, name: str) -> str:
        response = self.login(name)
        assert response.status_code == 200, response.text
        return response.json()["token"]

    def visible_user_ids(self, token: str) -> set[str]:
        response = self.get("/users", token)
        assert response.status_code == 200, response.text
        return {user["id"] for user in response.json()}

    @staticmethod
    def _headers(token: str | None) -> dict:
        return {"Authorization": f"Bearer {token}"} if token else {}


@pytest.fixture
def api():
    # Two engines on one in-memory database: direct access for the test itself, and the
    # app's side, which must only be used the way an async driver allows.
    connection = sqlite3.connect(":memory:", check_same_thread=False)
    sync_engine = create_engine("sqlite://", creator=lambda: connection, poolclass=StaticPool)
    async_side = create_engine("sqlite://", creator=lambda: connection, poolclass=StaticPool)
    _create_tables(sync_engine)
    async_side.dialect.is_async = True

    @event.listens_for(async_side, "before_cursor_execute")
    def _await_like_an_async_driver(*_):
        await_only(asyncio.sleep(0))

    async_engine = AsyncEngine(async_side)

    async def override_get_db():
        async with AsyncSessionLocal(bind=async_engine) as session:
            yield session

    app = FastAPI()
    app.include_router(users_endpoint.router, prefix="/users")
    app.dependency_overrides[get_db] = override_get_db
    yield Api(TestClient(app, raise_server_exceptions=False), sync_engine)
    connection.close()


@pytest.fixture
def alice(api):
    return api.add_user(api.add_tenant("acme"), "alice")


# --- token identity (H1) ------------------------------------------------------------


def test_old_token_does_not_follow_its_email_to_another_user(api, alice):
    token = api.token("alice")
    api.set_user(alice, email="alice.new@example.com")
    victim = api.add_user(api.add_tenant("globex"), "victim")
    api.set_user(victim, email="alice@example.com")

    assert api.visible_user_ids(token) == {str(alice)}


@pytest.mark.parametrize("claims", [
    {"email": "alice@example.com", "username": "alice"},  # tokens issued before `sub` existed
    {"sub": "not-a-uuid"},
    {"sub": ""},
    {"sub": 123},
    {"sub": "5b1c2c0e-0000-4000-8000-000000000000"},  # no such user
])
def test_token_without_a_valid_sub_is_401(api, alice, claims):
    assert api.get("/users", jwtService.createToken(claims)).status_code == 401


def test_garbage_token_is_401(api):
    assert api.get("/users", "garbage").status_code == 401


def test_token_from_register_identifies_the_new_user(api):
    api.add_tenant("acme")
    response = api.post("/register", {
        "email": "new@example.com", "username": "new", "password": PASSWORD, "tenant_slug": "acme",
    })

    assert response.status_code == 200, response.text
    assert api.visible_user_ids(response.json()["token"]) == {response.json()["id"]}


# --- account changes (H3) -----------------------------------------------------------


def test_update_returns_the_saved_user(api, alice):
    response = api.post("/update", {
        "id": str(alice), "username": "alice2", "first_name": "A", "last_name": "B",
    }, api.token("alice"))

    assert response.status_code == 200, response.text
    assert response.json()["username"] == "alice2"
    saved = api.get_user(alice)
    assert (saved.username, saved.first_name, saved.last_name) == ("alice2", "A", "B")


def test_change_email_returns_the_saved_user(api, alice):
    response = api.post("/email", {
        "id": str(alice), "email": "new@example.com", "current_password": PASSWORD,
    }, api.token("alice"))

    assert response.status_code == 200, response.text
    assert response.json()["email"] == api.get_user(alice).email == "new@example.com"


def test_change_email_to_a_used_one_is_409(api, alice):
    api.add_user(api.add_tenant("globex"), "bob")
    response = api.post("/email", {
        "id": str(alice), "email": "bob@example.com", "current_password": PASSWORD,
    }, api.token("alice"))

    assert response.status_code == 409, response.text
    assert api.get_user(alice).email == "alice@example.com"


def test_change_password_switches_the_login_password(api, alice):
    response = api.post("/password", {
        "id": str(alice), "password": "brand new", "current_password": PASSWORD,
    }, api.token("alice"))

    assert response.status_code == 200, response.text
    assert api.login("alice", "brand new").status_code == 200
    assert api.login("alice").status_code != 200


def test_email_given_up_and_registered_by_someone_else(api, alice):
    old_token = api.token("alice")
    changed = api.post("/email", {
        "id": str(alice), "email": "alice.new@example.com", "current_password": PASSWORD,
    }, old_token)
    assert changed.status_code == 200, changed.text
    api.add_tenant("globex")
    registered = api.post("/register", {
        "email": "alice@example.com", "username": "bob", "password": PASSWORD, "tenant_slug": "globex",
    })
    assert registered.status_code == 200, registered.text

    assert api.visible_user_ids(old_token) == {str(alice)}


# --- inactive users (M5) ------------------------------------------------------------


@pytest.mark.parametrize("state", [
    {"is_active": False},
    {"deleted_at": datetime(2026, 1, 1, tzinfo=timezone.utc)},
])
def test_disabled_user_is_locked_out(api, alice, state):
    token = api.token("alice")
    api.set_user(alice, **state)

    assert api.get("/users", token).status_code == 401
    assert api.login("alice").status_code == 401


# --- current password (M5) ----------------------------------------------------------


@pytest.mark.parametrize("path, change", [
    ("/email", {"email": "new@example.com"}),
    ("/password", {"password": "brand new"}),
])
@pytest.mark.parametrize("current_password, expected", [
    ({"current_password": "wrong"}, 403),
    ({}, 422),
])
def test_sensitive_change_needs_the_current_password(api, alice, path, change, current_password, expected):
    before = api.get_user(alice)
    response = api.post(path, {"id": str(alice), **change, **current_password}, api.token("alice"))

    assert response.status_code == expected, response.text
    after = api.get_user(alice)
    assert (after.email, after.hashed_password) == (before.email, before.hashed_password)


# --- token revocation (M5) ----------------------------------------------------------


def test_password_change_revokes_older_tokens(api, alice):
    old_tokens = [api.token("alice"), api.token("alice")]
    response = api.post("/password", {
        "id": str(alice), "password": "brand new", "current_password": PASSWORD,
    }, old_tokens[0])
    assert response.status_code == 200, response.text

    assert [api.get("/users", token).status_code for token in old_tokens] == [401, 401]
    new_token = api.login("alice", "brand new").json()["token"]
    assert api.visible_user_ids(new_token) == {str(alice)}


def test_token_without_a_version_is_401(api, alice):
    assert api.get("/users", jwtService.createToken({"sub": str(alice)})).status_code == 401


def test_rejected_password_change_keeps_tokens_valid(api, alice):
    token = api.token("alice")
    api.post("/password", {"id": str(alice), "password": "x", "current_password": "wrong"}, token)

    assert api.visible_user_ids(token) == {str(alice)}


# --- login errors (L2) --------------------------------------------------------------


@pytest.mark.parametrize("identity", [
    {"email": "nobody@example.com"},
    {"username": "nobody", "tenant_slug": "acme"},
    {"username": "alice", "tenant_slug": "no-such-tenant"},
])
def test_unknown_user_looks_like_a_wrong_password(api, alice, monkeypatch, identity):
    hash_checks = []
    real_checkpw = bcrypt.checkpw
    monkeypatch.setattr(bcrypt, "checkpw", lambda *args: hash_checks.append(1) or real_checkpw(*args))

    wrong_password = api.login("alice", "wrong")
    assert (wrong_password.status_code, len(hash_checks)) == (401, 1)
    unknown_user = api.post("/login", {**identity, "password": PASSWORD})
    # Same response and the same bcrypt work, so neither content nor timing tells them apart.
    assert (unknown_user.status_code, len(hash_checks)) == (401, 2)
    assert unknown_user.json() == wrong_password.json()


def test_password_too_long_for_bcrypt_is_a_wrong_password(api, alice):
    assert api.login("alice", "x" * 100).status_code == 401


# --- missing fields (L5) ------------------------------------------------------------


@pytest.mark.parametrize("path, body", [
    ("/login", {"password": PASSWORD}),
    ("/login", {"username": "", "password": PASSWORD}),
    ("/login", {"email": "alice@example.com"}),
    ("/register", {"email": "new@example.com"}),
    ("/update", {"username": "alice2"}),
    ("/update", {"username": None}),
    ("/email", {"current_password": PASSWORD}),
    ("/password", {"current_password": PASSWORD}),
])
def test_missing_required_field_is_422(api, alice, path, body):
    needs_id = path in ("/email", "/password") or body == {"username": None}
    body = {"id": str(alice), **body} if needs_id else body
    assert api.post(path, body, api.token("alice")).status_code == 422


def test_update_leaves_omitted_fields_unchanged(api, alice):
    token = api.token("alice")

    assert api.post("/update", {"id": str(alice), "username": "alice2"}, token).status_code == 200
    saved = api.get_user(alice)
    assert (saved.username, saved.first_name, saved.last_name) == ("alice2", "First", "Last")

    assert api.post("/update", {"id": str(alice), "first_name": None}, token).status_code == 200
    saved = api.get_user(alice)
    assert (saved.username, saved.first_name, saved.last_name) == ("alice2", None, "Last")


def test_info_does_not_print_the_user(api, alice, capsys):
    token = api.token("alice")
    capsys.readouterr()

    assert api.get("/", token).status_code == 200
    assert "User object" not in capsys.readouterr().out


# --- database errors (M10) ----------------------------------------------------------


def test_register_does_not_leak_database_errors(api, monkeypatch):
    logged = []
    monkeypatch.setattr(
        users_endpoint, "logger",
        SimpleNamespace(exception=lambda event, **_: logged.append((event, sys.exc_info()[1]))),
        raising=False,
    )
    User.__table__.drop(api.engine)

    response = api.post("/register", {
        "email": "new@example.com", "username": "new", "password": PASSWORD, "tenant_slug": "acme",
    })

    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}
    [(event, exc)] = logged
    assert event == "register_failed" and "no such table" in str(exc)
