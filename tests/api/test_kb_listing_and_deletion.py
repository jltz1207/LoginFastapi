"""List and delete endpoints the frontend needs, against a real SQLAlchemy session (SQLite).

Chroma, file storage and the checkpointer are replaced by recorders: these tests check
which rows change and which removals are asked for, not the stores themselves.
"""

import asyncio
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import httpx
import pytest
from fastapi import Depends, FastAPI
from sqlalchemy import select
from sqlite_db import SqliteDb

from app.api.v1.endpoints import chats as chat_endpoint
from app.api.v1.endpoints import knowledgeBases as kb_endpoint
from app.db.session import get_db
from app.models.asistantKnowledgeBase import AsistantKnowledgeBase, KbStatusEnum
from app.models.asistantMessage import AsistantMessage, RoleEnum
from app.models.document import Document, IngestionStatus
from app.models.user import User
from app.services import deletionService
from app.services.jwtService import getCurrentUser

T0 = datetime(2026, 12, 1, tzinfo=timezone.utc)


class Recorder:
    """Stands in for StoreIndexer, delete_file and the checkpointer thread delete."""

    def __init__(self):
        self.calls = []
        self.fail_chunks_once = False

    def delete_document_chunks(self, tenant_id, user_id, knowledge_base_id, document_id):
        self._chunks(("doc_chunks", tenant_id, user_id, knowledge_base_id, document_id))

    def delete_knowledge_base_chunks(self, tenant_id, user_id, knowledge_base_id):
        self._chunks(("kb_chunks", tenant_id, user_id, knowledge_base_id))

    def _chunks(self, call):
        if self.fail_chunks_once:
            self.fail_chunks_once = False
            raise RuntimeError("chroma is down")
        self.calls.append(call)

    def delete_file(self, bucket, key):
        self.calls.append(("file", key))

    async def delete_thread(self, thread_id):
        self.calls.append(("thread", thread_id))


class Api:
    def __init__(self, db: SqliteDb):
        self.db = db
        self.user_id, self.tenant_id = uuid.uuid4(), uuid.uuid4()
        self.other_user_id = uuid.uuid4()
        self.as_user = self.user_id

        async def current_user(session=Depends(get_db)):
            return (await session.execute(select(User).where(User.id == self.as_user))).scalars().one()

        self.app = FastAPI()
        self.app.include_router(kb_endpoint.router, prefix="/knowledgeBases")
        self.app.include_router(chat_endpoint.router, prefix="/chats")
        self.app.dependency_overrides = {get_db: db.get_db, getCurrentUser: current_user}

    async def add(self, *rows):
        # Not expired on commit, so the tests can keep reading ids from the seeded objects.
        async with self.db.sessions(expire_on_commit=False) as session:
            session.add_all(rows)
            await session.commit()

    async def seed_users(self):
        await self.add(
            User(id=self.user_id, tenant_id=self.tenant_id, email="a@b.c", username="a", hashed_password="x"),
            User(id=self.other_user_id, tenant_id=self.tenant_id, email="o@b.c", username="o", hashed_password="x"),
        )

    def kb(self, title, minutes=0, user_id=None, **fields):
        return AsistantKnowledgeBase(
            id=uuid.uuid4(),
            tenant_id=self.tenant_id,
            user_id=user_id or self.user_id,
            title=title,
            created_dt=T0 + timedelta(minutes=minutes),
            **fields,
        )

    def doc(self, kb, name, minutes=0, status=IngestionStatus.INDEXED, **fields):
        return Document(
            id=uuid.uuid4(),
            knowledge_base_id=kb.id,
            tenant_id=kb.tenant_id,
            user_id=kb.user_id,
            filename=name,
            file_extension="md",
            mime_type="text/markdown",
            file_size_bytes=10,
            storage_bucket="root",
            storage_key=f"key/{name}",
            status=status,
            created_dt=T0 + timedelta(minutes=minutes),
            **fields,
        )

    def message(self, kb, seq, content, **fields):
        return AsistantMessage(
            user_id=kb.user_id,
            tenant_id=kb.tenant_id,
            knowledge_base_id=kb.id,
            sequence_number=seq,
            role=RoleEnum.USER if seq % 2 else RoleEnum.AI,
            content=content,
            **fields,
        )

    async def request(self, method, url, **kwargs):
        transport = httpx.ASGITransport(app=self.app, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.request(method, url, **kwargs)

    async def get_row(self, model, row_id):
        async with self.db.sessions() as session:
            return (await session.execute(select(model).where(model.id == row_id))).scalars().one()


@pytest.fixture
def api(tmp_path, monkeypatch):
    recorder = Recorder()
    monkeypatch.setattr(deletionService, "get_vector_store_indexer", lambda: recorder)
    monkeypatch.setattr(deletionService, "delete_file", recorder.delete_file)
    monkeypatch.setattr(deletionService, "_delete_thread", recorder.delete_thread)
    api = Api(SqliteDb(tmp_path / "api.db"))
    api.recorder = recorder
    return api


def run(coro):
    return asyncio.run(coro)


# --- listing -------------------------------------------------------------------------


def test_list_knowledge_bases_returns_own_live_ones_newest_first(api):
    old, new = api.kb("old", 0), api.kb("new", 5)
    gone = api.kb("gone", 9, deleted_at=T0)
    foreign = api.kb("foreign", 7, user_id=api.other_user_id)

    async def go():
        await api.seed_users()
        await api.add(old, new, gone, foreign)
        return await api.request("GET", "/knowledgeBases")

    response = run(go())

    assert response.status_code == 200
    assert [kb["title"] for kb in response.json()] == ["new", "old"]


def test_list_documents_of_a_knowledge_base(api):
    kb, other_kb = api.kb("kb"), api.kb("other")
    a = api.doc(kb, "a.md", 0)
    b = api.doc(kb, "b.md", 5, status=IngestionStatus.PENDING)
    deleted = api.doc(kb, "deleted.md", 9, deleted_at=T0)
    elsewhere = api.doc(other_kb, "elsewhere.md", 1)

    async def go():
        await api.seed_users()
        await api.add(kb, other_kb, a, b, deleted, elsewhere)
        return await api.request("GET", f"/knowledgeBases/{kb.id}/documents")

    response = run(go())

    assert response.status_code == 200
    assert [(d["filename"], d["status"]) for d in response.json()] == [("b.md", "PENDING"), ("a.md", "INDEXED")]


def test_list_documents_of_someone_elses_knowledge_base_is_404(api):
    foreign = api.kb("foreign", user_id=api.other_user_id)

    async def go():
        await api.seed_users()
        await api.add(foreign, api.doc(foreign, "secret.md"))
        return await api.request("GET", f"/knowledgeBases/{foreign.id}/documents")

    assert run(go()).status_code == 404


def test_messages_are_the_latest_n_oldest_first(api):
    kb = api.kb("kb")
    rows = [api.message(kb, seq, f"m{seq}") for seq in range(1, 6)]
    rows.append(api.message(kb, 6, "hidden", deleted_at=T0))

    async def go():
        await api.seed_users()
        await api.add(kb, *rows)
        everything = await api.request("GET", "/chats/messages", params={"knowledge_base_id": str(kb.id)})
        latest = await api.request("GET", "/chats/messages", params={"knowledge_base_id": str(kb.id), "limit": 2})
        return everything, latest

    everything, latest = run(go())

    assert [m["content"] for m in everything.json()] == ["m1", "m2", "m3", "m4", "m5"]
    assert [(m["content"], m["role"]) for m in latest.json()] == [("m4", "AI"), ("m5", "USER")]


def test_messages_of_someone_elses_knowledge_base_is_404(api):
    foreign = api.kb("foreign", user_id=api.other_user_id)

    async def go():
        await api.seed_users()
        await api.add(foreign, api.message(foreign, 1, "secret"))
        return await api.request("GET", "/chats/messages", params={"knowledge_base_id": str(foreign.id)})

    assert run(go()).status_code == 404


# --- delete a document ---------------------------------------------------------------


def test_delete_document_soft_deletes_the_row_and_removes_chunks_and_file(api):
    kb = api.kb("kb")
    doc = api.doc(kb, "a.md")

    async def go():
        await api.seed_users()
        await api.add(kb, doc)
        deleted = await api.request("DELETE", f"/knowledgeBases/documents/{doc.id}")
        after = await api.request("GET", f"/knowledgeBases/documents/{doc.id}")
        return deleted, after, await api.get_row(Document, doc.id)

    deleted, after, row = run(go())

    assert deleted.status_code == 204
    assert after.status_code == 404
    assert row.deleted_at is not None
    assert api.recorder.calls == [
        ("doc_chunks", str(api.tenant_id), str(api.user_id), str(kb.id), str(doc.id)),
        ("file", "key/a.md"),
    ]


def test_document_being_processed_cannot_be_deleted(api):
    kb = api.kb("kb")
    doc = api.doc(kb, "a.md", status=IngestionStatus.PROCESSING)

    async def go():
        await api.seed_users()
        await api.add(kb, doc)
        response = await api.request("DELETE", f"/knowledgeBases/documents/{doc.id}")
        return response, await api.get_row(Document, doc.id)

    response, row = run(go())

    assert response.status_code == 409
    assert row.deleted_at is None
    assert api.recorder.calls == []


def test_someone_elses_document_is_404(api):
    foreign = api.kb("foreign", user_id=api.other_user_id)
    doc = api.doc(foreign, "secret.md")

    async def go():
        await api.seed_users()
        await api.add(foreign, doc)
        response = await api.request("DELETE", f"/knowledgeBases/documents/{doc.id}")
        return response, await api.get_row(Document, doc.id)

    response, row = run(go())

    assert response.status_code == 404
    assert row.deleted_at is None
    assert api.recorder.calls == []


def test_retrying_a_delete_finishes_a_failed_removal(api):
    kb = api.kb("kb")
    doc = api.doc(kb, "a.md")
    api.recorder.fail_chunks_once = True

    async def go():
        await api.seed_users()
        await api.add(kb, doc)
        first = await api.request("DELETE", f"/knowledgeBases/documents/{doc.id}")
        second = await api.request("DELETE", f"/knowledgeBases/documents/{doc.id}")
        return first, second

    first, second = run(go())

    assert first.status_code == 500
    assert second.status_code == 204
    assert [call[0] for call in api.recorder.calls] == ["doc_chunks", "file"]


# --- delete a knowledge base ---------------------------------------------------------


def test_delete_knowledge_base_removes_documents_messages_chunks_files_and_thread(api):
    kb, kept = api.kb("kb"), api.kb("kept")
    a, b = api.doc(kb, "a.md"), api.doc(kb, "b.md", status=IngestionStatus.FAILED)
    earlier = api.doc(kb, "earlier.md", deleted_at=T0)
    other = api.doc(kept, "other.md")
    message = api.message(kb, 1, "hi")

    async def go():
        await api.seed_users()
        await api.add(kb, kept, a, b, earlier, other, message)
        response = await api.request("DELETE", f"/knowledgeBases/{kb.id}")
        listed = await api.request("GET", "/knowledgeBases")
        rows = [await api.get_row(Document, d.id) for d in (a, b, other)]
        return response, listed, rows, await api.get_row(AsistantKnowledgeBase, kb.id), await api.get_row(
            AsistantMessage, message.id
        )

    response, listed, (row_a, row_b, row_other), kb_row, message_row = run(go())

    assert response.status_code == 204
    assert [k["title"] for k in listed.json()] == ["kept"]
    assert kb_row.deleted_at is not None and kb_row.status == KbStatusEnum.DELETED
    assert row_a.deleted_at is not None and row_b.deleted_at is not None
    assert row_other.deleted_at is None
    assert message_row.deleted_at is not None
    calls = api.recorder.calls
    assert calls[0] == ("kb_chunks", str(api.tenant_id), str(api.user_id), str(kb.id))
    assert sorted(c[1] for c in calls if c[0] == "file") == ["key/a.md", "key/b.md", "key/earlier.md"]
    assert calls[-1] == ("thread", f"{api.user_id}::{kb.id}")


def test_knowledge_base_with_a_document_being_processed_cannot_be_deleted(api):
    kb = api.kb("kb")
    done = api.doc(kb, "done.md")
    busy = api.doc(kb, "busy.md", status=IngestionStatus.PROCESSING)

    async def go():
        await api.seed_users()
        await api.add(kb, done, busy)
        response = await api.request("DELETE", f"/knowledgeBases/{kb.id}")
        return response, await api.get_row(Document, done.id), await api.get_row(AsistantKnowledgeBase, kb.id)

    response, done_row, kb_row = run(go())

    assert response.status_code == 409
    # rolled back: the document that could have been deleted is kept too
    assert done_row.deleted_at is None
    assert kb_row.deleted_at is None
    assert api.recorder.calls == []


def test_someone_elses_knowledge_base_is_404(api):
    foreign = api.kb("foreign", user_id=api.other_user_id)

    async def go():
        await api.seed_users()
        await api.add(foreign)
        response = await api.request("DELETE", f"/knowledgeBases/{foreign.id}")
        return response, await api.get_row(AsistantKnowledgeBase, foreign.id)

    response, row = run(go())

    assert response.status_code == 404
    assert row.deleted_at is None
