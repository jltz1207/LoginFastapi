"""A real SQLAlchemy async engine over a SQLite file, for tests that need a real pool,
real transactions and real constraints without a PostgreSQL server.

`aiosqlite` is not a dependency of this project. The stdlib driver is enough here: the
async engine only needs a dialect that says it is async, and every statement simply runs
synchronously inside SQLAlchemy's greenlet.
"""

from contextlib import asynccontextmanager

from sqlalchemy import create_engine
from sqlalchemy.dialects import registry
from sqlalchemy.dialects.sqlite.pysqlite import SQLiteDialect_pysqlite
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker
from sqlalchemy.pool import AsyncAdaptedQueuePool

import app.models  # noqa: F401 - registers every table on Base.metadata
from app.db.session import Base


class AsyncMarkedSqliteDialect(SQLiteDialect_pysqlite):
    is_async = True
    supports_statement_cache = True


registry.register("sqlite.asyncmarked", __name__, "AsyncMarkedSqliteDialect")


class SqliteDb:
    def __init__(self, path):
        plain_engine = create_engine(f"sqlite:///{path}")
        Base.metadata.create_all(plain_engine)
        plain_engine.dispose()
        sync_engine = create_engine(
            f"sqlite+asyncmarked:///{path}",
            poolclass=AsyncAdaptedQueuePool,
            connect_args={"check_same_thread": False},
        )
        self.pool = sync_engine.pool
        # same options as `AsyncSessionLocal`: objects expire on commit
        self.sessions = async_sessionmaker(autocommit=False, autoflush=False, bind=AsyncEngine(sync_engine))

    def checked_out(self) -> int:
        return self.pool.checkedout()

    async def get_db(self):
        """Stands in for the `get_db` dependency."""
        async with self.sessions() as session:
            yield session

    @asynccontextmanager
    async def get_db_ctx(self):
        async with self.sessions() as session:
            yield session
