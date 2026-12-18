"""Accounts and knowledge bases through the real router, async driver and PostgreSQL.

Endpoints and status codes that are being changed on other branches are left out on purpose;
rejections only assert "a 4xx, and nothing was written".
"""

from __future__ import annotations

import asyncio
import uuid

import httpx
import pytest
from fastapi import FastAPI
from integration_database import run_async
from sqlalchemy import func, select

from app.api.v1.api import api_router
from app.db.session import get_db
from app.models import AsistantKnowledgeBase, Tenant, User
from app.models.asistantKnowledgeBase import KbStatusEnum
from app.models.tenant import TenantStatus

PASSWORD = "Correct-Horse-9-Battery"


@pytest.fixture
def app(session_factory) -> FastAPI:
    # Not app.main: its lifespan starts the checkpointer and the ingestion worker.
    application = FastAPI()
    application.include_router(api_router, prefix="/api/v1")

    async def _get_test_db():
        async with session_factory() as session:
            yield session

    application.dependency_overrides[get_db] = _get_test_db
    return application


def _client(app: FastAPI) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test/api/v1")


async def _add_tenant(session_factory, slug: str, status: TenantStatus = TenantStatus.ACTIVE) -> uuid.UUID:
    tenant_id = uuid.uuid4()
    async with session_factory() as db:
        db.add(Tenant(id=tenant_id, name=slug, slug=slug, status=status))
        await db.commit()
    return tenant_id


async def _count_users(session_factory) -> int:
    async with session_factory() as db:
        return (await db.execute(select(func.count()).select_from(User))).scalar_one()


def _registration(username: str, tenant_slug: str, email: str | None = None) -> dict:
    return {
        "email": email or f"{username}@{tenant_slug}.example.com",
        "username": username,
        "password": PASSWORD,
        "tenant_slug": tenant_slug,
    }


async def _register(client: httpx.AsyncClient, username: str, tenant_slug: str) -> dict:
    response = await client.post("/users/register", json=_registration(username, tenant_slug))
    assert response.is_success, response.text
    return response.json()


def _bearer(user: dict) -> dict:
    return {"Authorization": f"Bearer {user['token']}"}


def test_register_stores_the_user_in_the_requested_tenant(app, session_factory):
    async def scenario():
        tenant_id = await _add_tenant(session_factory, "acme")
        async with _client(app) as client:
            body = await _register(client, "alice", "acme")

        assert body["tenant_id"] == str(tenant_id)
        assert body["email"] == "alice@acme.example.com"
        assert body["token"]
        assert not {"password", "hashed_password"} & body.keys()

        async with session_factory() as db:
            row = (await db.execute(select(User))).scalar_one()
        assert str(row.id) == body["id"]
        assert row.tenant_id == tenant_id
        assert row.is_active is True
        assert row.created_dt is not None
        assert PASSWORD not in row.hashed_password

    run_async(scenario())


@pytest.mark.parametrize("status", [None, TenantStatus.PENDING, TenantStatus.SUSPENDED])
def test_register_rejects_an_unknown_or_inactive_tenant(app, session_factory, status):
    async def scenario():
        if status is not None:
            await _add_tenant(session_factory, "acme", status)
        async with _client(app) as client:
            response = await client.post("/users/register", json=_registration("alice", "acme"))
        assert response.is_client_error
        assert await _count_users(session_factory) == 0

    run_async(scenario())


@pytest.mark.parametrize(
    "duplicate",
    [
        _registration("bob", "acme", email="alice@acme.example.com"),
        _registration("alice", "acme", email="someone-else@acme.example.com"),
    ],
    ids=["same-email", "same-username-in-tenant"],
)
def test_register_rejects_a_duplicate(app, session_factory, duplicate):
    async def scenario():
        await _add_tenant(session_factory, "acme")
        async with _client(app) as client:
            await _register(client, "alice", "acme")
            response = await client.post("/users/register", json=duplicate)
        assert response.is_client_error
        assert await _count_users(session_factory) == 1

    run_async(scenario())


def test_concurrent_registrations_with_one_email_create_one_user(app, session_factory):
    """The endpoint's pre-check can race; the unique index on email has to settle it."""

    async def scenario():
        await _add_tenant(session_factory, "acme")
        async with _client(app) as client:
            responses = await asyncio.gather(
                *(
                    client.post(
                        "/users/register",
                        json=_registration(f"alice{i}", "acme", email="alice@acme.example.com"),
                    )
                    for i in range(4)
                )
            )
        assert sum(r.is_success for r in responses) == 1
        assert sum(r.is_client_error for r in responses) == 3
        assert await _count_users(session_factory) == 1

    run_async(scenario())


def test_login_by_email_returns_a_usable_token(app, session_factory):
    async def scenario():
        await _add_tenant(session_factory, "acme")
        async with _client(app) as client:
            registered = await _register(client, "alice", "acme")
            login = await client.post("/users/login", json={"email": registered["email"], "password": PASSWORD})
            assert login.is_success, login.text
            assert login.json()["id"] == registered["id"]

            me = await client.get(f"/users/user/{registered['id']}", headers=_bearer(login.json()))
        assert me.is_success, me.text
        assert me.json()["username"] == "alice"

    run_async(scenario())


def test_login_by_username_picks_the_user_of_the_given_tenant(app, session_factory):
    async def scenario():
        await _add_tenant(session_factory, "acme")
        await _add_tenant(session_factory, "globex")
        async with _client(app) as client:
            for slug in ("acme", "globex"):
                registered = await _register(client, "alice", slug)
                login = await client.post(
                    "/users/login", json={"username": "alice", "tenant_slug": slug, "password": PASSWORD}
                )
                assert login.is_success, login.text
                assert login.json()["id"] == registered["id"]

    run_async(scenario())


def test_listing_users_stays_within_the_tenant(app, session_factory):
    async def scenario():
        await _add_tenant(session_factory, "acme")
        await _add_tenant(session_factory, "globex")
        async with _client(app) as client:
            alice = await _register(client, "alice", "acme")
            bob = await _register(client, "bob", "acme")
            mallory = await _register(client, "mallory", "globex")

            acme = await client.get("/users/users", headers=_bearer(alice))
            globex = await client.get("/users/users", headers=_bearer(mallory))
            foreign = await client.get(f"/users/user/{alice['id']}", headers=_bearer(mallory))

        assert {user["id"] for user in acme.json()} == {alice["id"], bob["id"]}
        assert {user["id"] for user in globex.json()} == {mallory["id"]}
        assert foreign.status_code == 404

    run_async(scenario())


def test_listing_users_requires_a_token(app):
    async def scenario():
        async with _client(app) as client:
            response = await client.get("/users/users")
        assert response.status_code == 401

    run_async(scenario())


def test_create_knowledge_base_belongs_to_the_caller(app, session_factory):
    async def scenario():
        tenant_id = await _add_tenant(session_factory, "acme")
        async with _client(app) as client:
            alice = await _register(client, "alice", "acme")
            response = await client.post("/knowledgeBases/create", json={"title": "Handbook"}, headers=_bearer(alice))
        assert response.is_success, response.text
        body = response.json()
        assert body["title"] == "Handbook"
        assert body["status"] == "ACTIVE"
        assert body["user_id"] == alice["id"]
        assert body["tenant_id"] == str(tenant_id)

        async with session_factory() as db:
            row = (await db.execute(select(AsistantKnowledgeBase))).scalar_one()
        assert str(row.id) == body["id"]
        assert row.user_id == uuid.UUID(alice["id"])
        assert row.tenant_id == tenant_id
        assert row.status is KbStatusEnum.ACTIVE

    run_async(scenario())


def test_two_users_can_use_the_same_knowledge_base_title(app, session_factory):
    async def scenario():
        await _add_tenant(session_factory, "acme")
        async with _client(app) as client:
            for username in ("alice", "bob"):
                user = await _register(client, username, "acme")
                response = await client.post(
                    "/knowledgeBases/create", json={"title": "Handbook"}, headers=_bearer(user)
                )
                assert response.is_success, response.text

    run_async(scenario())
