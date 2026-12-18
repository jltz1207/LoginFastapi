"""Fixtures for the tests that need a real PostgreSQL.

They are skipped unless TEST_DATABASE_URL is set. It must point at a throwaway database that
is already migrated and whose name contains `test`, because every test starts by deleting
all users, knowledge bases, messages and documents in it:

    DATABASE_URL=$TEST_DATABASE_URL uv run alembic upgrade head
    uv run python -m pytest tests/integration
"""

from __future__ import annotations

import os

import pytest
from integration_database import UnsafeDatabaseError, ensure_test_database, run_async
from sqlalchemy import delete, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.models import AsistantKnowledgeBase, AsistantMessage, Document, Tenant, User

# Seeded by the add_tenants migration, so it is part of the schema and stays.
DEFAULT_TENANT_SLUG = "default"


async def _check_connected_database(engine: AsyncEngine) -> None:
    async with engine.connect() as conn:
        # Asked again after connecting: a `dbname` query parameter overrides the URL path.
        ensure_test_database((await conn.execute(text("SELECT current_database()"))).scalar_one())
        migrated = (await conn.execute(text("SELECT to_regclass('alembic_version') IS NOT NULL"))).scalar_one()
    if not migrated:
        raise UnsafeDatabaseError("the test database is not migrated: run `alembic upgrade head` on it first")


@pytest.fixture(scope="session")
def _checked_session_factory() -> async_sessionmaker:
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set")
    # NullPool: every run_async() call has its own event loop, and an async connection
    # cannot be reused on another loop.
    engine = create_async_engine(url, poolclass=NullPool)
    try:
        ensure_test_database(make_url(url).database)
        run_async(_check_connected_database(engine))
    except UnsafeDatabaseError as exc:
        pytest.fail(str(exc), pytrace=False)
    return async_sessionmaker(bind=engine, autoflush=False)


async def _delete_all_rows(session_factory: async_sessionmaker) -> None:
    async with session_factory() as db:
        for model in (Document, AsistantMessage, AsistantKnowledgeBase, User):
            await db.execute(delete(model))
        await db.execute(delete(Tenant).where(Tenant.slug != DEFAULT_TENANT_SLUG))
        await db.commit()


@pytest.fixture
def session_factory(_checked_session_factory: async_sessionmaker) -> async_sessionmaker:
    """Sessions on an empty PostgreSQL test database."""
    run_async(_delete_all_rows(_checked_session_factory))
    return _checked_session_factory
