"""POST /chat against a real SQLAlchemy pool: connections held and what gets stored."""

import asyncio
import json
import uuid

import httpx
import pytest
from fastapi import Depends, FastAPI
from sqlalchemy import select
from sqlite_db import SqliteDb

from app.agent.dependencies import get_compiled_graph
from app.api.v1.endpoints import chats as chat_endpoint
from app.db.session import get_db
from app.models.asistantKnowledgeBase import AsistantKnowledgeBase
from app.models.asistantMessage import AsistantMessage, RoleEnum
from app.models.user import User
from app.services.jwtService import getCurrentUser


class AnsweringGraph:
    """Answers "ok" and records how many pooled connections are in use while it streams."""

    def __init__(self, db: SqliteDb):
        self._db = db
        self.checked_out = []

    async def astream_events(self, input, config, version):
        self.checked_out.append(self._db.checked_out())
        await asyncio.sleep(0)
        yield {
            "event": "on_chain_end",
            "name": "respond",
            "metadata": {"langgraph_node": "respond"},
            "tags": [],
            "data": {"output": {"answer": "ok"}},
        }
        self.checked_out.append(self._db.checked_out())


class ChatApp:
    """The chat router on a real HTTP stack, with auth and endpoint sharing one `get_db` session."""

    def __init__(self, db: SqliteDb):
        self.db = db
        self.graph = AnsweringGraph(db)
        self.user_id, self.tenant_id, self.kb_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()

        async def current_user(session=Depends(get_db)):
            return (await session.execute(select(User).where(User.id == self.user_id))).scalars().one()

        self.app = FastAPI()
        self.app.include_router(chat_endpoint.router)
        self.app.dependency_overrides = {
            get_db: db.get_db,
            getCurrentUser: current_user,
            get_compiled_graph: lambda: self.graph,
        }

    async def seed(self):
        async with self.db.sessions() as session:
            session.add(
                User(id=self.user_id, tenant_id=self.tenant_id, email="a@b.c", username="a", hashed_password="x")
            )
            session.add(AsistantKnowledgeBase(id=self.kb_id, tenant_id=self.tenant_id, user_id=self.user_id))
            await session.commit()

    async def ask(self, question="hi") -> list[dict]:
        transport = httpx.ASGITransport(app=self.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/chat", json={"question": question, "knowledge_base_id": str(self.kb_id)}
            )
        assert response.status_code == 200
        return [json.loads(line.removeprefix("data: ")) for line in response.text.split("\n\n") if line]

    async def messages(self) -> list[AsistantMessage]:
        async with self.db.sessions() as session:
            stmt = select(AsistantMessage).order_by(AsistantMessage.sequence_number)
            return list((await session.execute(stmt)).scalars())


@pytest.fixture
def chat_app(tmp_path, monkeypatch):
    db = SqliteDb(tmp_path / "chat.db")
    monkeypatch.setattr(chat_endpoint, "get_db_ctx", db.get_db_ctx)
    return ChatApp(db)


def test_no_connection_is_held_while_the_graph_streams(chat_app):
    async def run():
        await chat_app.seed()
        return await chat_app.ask(), await chat_app.messages()

    events, stored = asyncio.run(run())

    assert chat_app.graph.checked_out == [0, 0]
    assert events == [{"type": "token", "content": "ok"}, {"type": "done"}]
    assert [(m.role, m.content, m.sequence_number) for m in stored] == [
        (RoleEnum.USER, "hi", 1),
        (RoleEnum.AI, "ok", 2),
    ]
    assert {(m.user_id, m.tenant_id, m.knowledge_base_id) for m in stored} == {
        (chat_app.user_id, chat_app.tenant_id, chat_app.kb_id)
    }
    assert chat_app.db.checked_out() == 0


def test_more_concurrent_streams_than_pool_connections(chat_app):
    """20 streams are open at once with a 5 + 10 pool; none of them may hold a connection."""

    async def run():
        await chat_app.seed()
        all_streaming = asyncio.Barrier(20)

        class WaitingGraph(AnsweringGraph):
            async def astream_events(self, input, config, version):
                await all_streaming.wait()
                async for event in super().astream_events(input, config, version):
                    yield event

        chat_app.graph = WaitingGraph(chat_app.db)
        async with asyncio.timeout(10):
            return await asyncio.gather(*(chat_app.ask() for _ in range(20)))

    results = asyncio.run(run())

    assert all(events[-1] == {"type": "done"} for events in results)
