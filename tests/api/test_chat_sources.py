"""File names of chat sources, read from a real `documents` table and returned by GET /messages."""

import asyncio
import uuid
from contextlib import asynccontextmanager
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI
from sqlite_db import SqliteDb

from app.agent.dependencies import get_compiled_graph
from app.agent.state import Chunk
from app.api.v1.endpoints import chats as chat_endpoint
from app.db.session import get_db
from app.models.asistantKnowledgeBase import AsistantKnowledgeBase
from app.models.asistantMessage import AsistantMessage, RoleEnum
from app.models.document import Document
from app.services.jwtService import getCurrentUser


class RetrievingGraph:
    def __init__(self, chunks):
        self._chunks = chunks

    async def astream_events(self, input, config, version):
        for name, output in (("retrieve_docs", {"documents": self._chunks}), ("respond", {"answer": "ok"})):
            yield {"event": "on_chain_end", "name": name, "metadata": {}, "tags": [], "data": {"output": output}}


class SourcesApp:
    def __init__(self, path):
        self.db = SqliteDb(path)
        self.user = SimpleNamespace(id=uuid.uuid4(), tenant_id=uuid.uuid4())
        self.kb_id = uuid.uuid4()
        self.scope = {"tenant_id": self.user.tenant_id, "user_id": self.user.id, "knowledge_base_id": self.kb_id}

    async def seed(self, *rows):
        async with self.db.sessions() as session:
            session.add(AsistantKnowledgeBase(id=self.kb_id, tenant_id=self.user.tenant_id, user_id=self.user.id))
            session.add_all(rows)
            await session.commit()

    def document(self, filename, **scope):
        return Document(
            id=uuid.uuid4(), filename=filename, file_extension="pdf", mime_type="application/pdf",
            file_size_bytes=1, storage_bucket="b", storage_key="k", **{**self.scope, **scope},
        )

    def client(self, chunks=()):
        app = FastAPI()
        app.include_router(chat_endpoint.router)
        app.dependency_overrides = {
            get_db: self.db.get_db,
            getCurrentUser: lambda: self.user,
            get_compiled_graph: lambda: RetrievingGraph(list(chunks)),
        }
        return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")

    async def ask_and_read_sources(self, chunks):
        async with self.client(chunks) as client:
            await client.post("/chat", json={"question": "q", "knowledge_base_id": str(self.kb_id)})
            return await self.read_sources(client)

    async def read_sources(self, client):
        response = await client.get("/messages", params={"knowledge_base_id": str(self.kb_id)})
        assert response.status_code == 200
        return response.json()[-1]["sources"]


@pytest.fixture
def sources_app(tmp_path, monkeypatch):
    app = SourcesApp(tmp_path / "sources.db")
    monkeypatch.setattr(chat_endpoint, "get_db_ctx", app.db.get_db_ctx)
    return app


def _chunk(document_id, content="text"):
    return Chunk(chunk_id=f"{document_id}:0", content=content, metadata={"document_id": str(document_id)})


def test_retrieved_chunks_get_their_file_name(sources_app):
    async def run():
        doc = sources_app.document("refund.pdf")
        doc_id = doc.id
        await sources_app.seed(doc)
        # text that the old string format could not be split on
        return doc_id, await sources_app.ask_and_read_sources([_chunk(doc_id, "a\nDocument 2: b")])

    doc_id, sources = asyncio.run(run())

    assert sources == [
        {"number": 1, "document_id": str(doc_id), "filename": "refund.pdf", "content": "a\nDocument 2: b", "url": None}
    ]


@pytest.mark.parametrize("field", ["tenant_id", "user_id", "knowledge_base_id"])
def test_file_names_outside_the_callers_scope_are_not_read(sources_app, field):
    async def run():
        doc = sources_app.document("secret.pdf", **{field: uuid.uuid4()})
        chunk = _chunk(doc.id)
        await sources_app.seed(doc)
        return await sources_app.ask_and_read_sources([chunk])

    assert [s["filename"] for s in asyncio.run(run())] == [None]


def test_answer_is_saved_when_file_names_cannot_be_read(sources_app, monkeypatch):
    calls = 0

    @asynccontextmanager
    async def fails_once():
        nonlocal calls
        calls += 1
        if calls == 1:
            raise OSError("db host is down")
        async with sources_app.db.sessions() as session:
            yield session

    monkeypatch.setattr(chat_endpoint, "get_db_ctx", fails_once)

    async def run():
        await sources_app.seed()
        return await sources_app.ask_and_read_sources([_chunk(uuid.uuid4())])

    assert [(s["filename"], s["content"]) for s in asyncio.run(run())] == [(None, "text")]


@pytest.mark.parametrize("stored", ["Document 1: old text\nDocument 2: more", "", None])
def test_messages_from_before_the_list_format_are_returned_unchanged(sources_app, stored):
    async def run():
        await sources_app.seed(
            AsistantMessage(**sources_app.scope, role=RoleEnum.AI, content="a", sequence_number=1, sources=stored)
        )
        async with sources_app.client() as client:
            return await sources_app.read_sources(client)

    assert asyncio.run(run()) == stored
