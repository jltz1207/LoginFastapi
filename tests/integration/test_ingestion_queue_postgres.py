"""Claim / lease / fencing SQL of app/ingestion/repository.py on a real PostgreSQL.

`FOR UPDATE SKIP LOCKED`, interval arithmetic and row counts cannot be checked with a fake session.
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from integration_database import run_async
from sqlalchemy import func, select, update

from app.ingestion.repository import LEASE_EXPIRED_MESSAGE, SqlIngestionRepository, claim_next_statement
from app.models.document import Document, IngestionStatus

LEASE_SECONDS = 600
MAX_ATTEMPTS = 3
FIRST_UPLOAD = datetime(2026, 1, 1, tzinfo=timezone.utc)


@pytest.fixture
def repository(session_factory) -> SqlIngestionRepository:
    return SqlIngestionRepository(session_factory)


async def _add_document(session_factory, *, minute: int = 0, **overrides) -> uuid.UUID:
    """`minute` orders the uploads. `processing_started_at` may be a SQL expression."""
    document_id = uuid.uuid4()
    values = {
        "id": document_id,
        "knowledge_base_id": uuid.uuid4(),
        "user_id": uuid.uuid4(),
        "tenant_id": uuid.uuid4(),
        "filename": "handbook.pdf",
        "file_extension": "pdf",
        "mime_type": "application/pdf",
        "file_size_bytes": 1,
        "storage_bucket": "bucket",
        "storage_key": "key",
        "created_dt": FIRST_UPLOAD + timedelta(minutes=minute),
    }
    async with session_factory() as db:
        db.add(Document(**(values | overrides)))
        await db.commit()
    return document_id


async def _load(session_factory, document_id: uuid.UUID) -> Document:
    async with session_factory() as db:
        return (await db.execute(select(Document).where(Document.id == document_id))).scalar_one()


def _started(seconds_ago: int):
    # The database clock, which is also what the lease check compares with.
    return func.now() - timedelta(seconds=seconds_ago)


async def _expire_lease(session_factory, document_id: uuid.UUID) -> None:
    async with session_factory() as db:
        await db.execute(
            update(Document)
            .where(Document.id == document_id)
            .values(processing_started_at=_started(LEASE_SECONDS + 60))
        )
        await db.commit()


# --- claim ---


def test_claim_on_an_empty_queue_returns_none(repository):
    assert run_async(repository.claim_next()) is None


def test_claim_takes_the_oldest_pending_document_and_starts_the_lease(repository, session_factory):
    async def scenario():
        newer = await _add_document(session_factory, minute=2)
        older = await _add_document(session_factory, minute=1, error_message="previous attempt failed")

        assert await repository.claim_next() == (older, 1)

        row = await _load(session_factory, older)
        assert row.status is IngestionStatus.PROCESSING
        assert row.attempt_count == 1
        assert row.processing_started_at is not None
        assert row.error_message is None
        assert (await _load(session_factory, newer)).status is IngestionStatus.PENDING

    run_async(scenario())


def test_claim_ignores_deleted_and_non_pending_documents(repository, session_factory):
    async def scenario():
        await _add_document(session_factory, deleted_at=func.now())
        for status in (IngestionStatus.PROCESSING, IngestionStatus.INDEXED, IngestionStatus.FAILED):
            await _add_document(session_factory, status=status)
        assert await repository.claim_next() is None

    run_async(scenario())


def test_claim_skips_a_row_another_worker_has_locked(repository, session_factory):
    async def scenario():
        first = await _add_document(session_factory, minute=1)
        second = await _add_document(session_factory, minute=2)

        async with session_factory() as other_worker:
            locked = (await other_worker.execute(claim_next_statement())).one()
            assert locked.id == first
            # Still uncommitted. Without SKIP LOCKED these calls would wait for the lock.
            assert await asyncio.wait_for(repository.claim_next(), timeout=10) == (second, 1)
            assert await asyncio.wait_for(repository.claim_next(), timeout=10) is None
            await other_worker.rollback()

        # The other worker died before committing, so its document is available again.
        assert await repository.claim_next() == (first, 1)

    run_async(scenario())


def test_concurrent_claims_never_return_the_same_document(repository, session_factory):
    async def scenario():
        documents = {await _add_document(session_factory, minute=i) for i in range(5)}
        claims = [c for c in await asyncio.gather(*(repository.claim_next() for _ in range(10))) if c]
        # A claim that loses a race may come back empty, so drain what is left.
        while claim := await repository.claim_next():
            claims.append(claim)
        assert len(claims) == len(documents)
        assert set(claims) == {(document_id, 1) for document_id in documents}

    run_async(scenario())


# --- lease ---


def test_requeue_stale_handles_only_expired_leases(repository, session_factory):
    async def scenario():
        expired = {"status": IngestionStatus.PROCESSING, "processing_started_at": _started(LEASE_SECONDS + 60)}
        retryable = await _add_document(session_factory, attempt_count=MAX_ATTEMPTS - 1, **expired)
        exhausted = await _add_document(session_factory, attempt_count=MAX_ATTEMPTS, **expired)
        running = await _add_document(
            session_factory,
            attempt_count=1,
            status=IngestionStatus.PROCESSING,
            processing_started_at=_started(LEASE_SECONDS - 60),
        )

        assert await repository.requeue_stale(LEASE_SECONDS, MAX_ATTEMPTS) == 2

        row = await _load(session_factory, retryable)
        assert row.status is IngestionStatus.PENDING
        assert row.processing_started_at is None
        assert row.attempt_count == MAX_ATTEMPTS - 1

        row = await _load(session_factory, exhausted)
        assert row.status is IngestionStatus.FAILED
        assert row.error_message == LEASE_EXPIRED_MESSAGE

        row = await _load(session_factory, running)
        assert row.status is IngestionStatus.PROCESSING
        assert row.processing_started_at is not None

        assert await repository.requeue_stale(LEASE_SECONDS, MAX_ATTEMPTS) == 0
        assert await repository.claim_next() == (retryable, MAX_ATTEMPTS)

    run_async(scenario())


# --- fencing ---


async def _write_everything(repository, document_id: uuid.UUID, attempt: int) -> list[bool]:
    return [
        await repository.save_content(document_id, attempt, raw_text="stale", page_count=9, summary="stale"),
        await repository.mark_indexed(document_id, attempt, chunk_count=9, token_count=9, error_message="stale"),
        await repository.mark_failed(document_id, attempt, "stale"),
    ]


def test_a_worker_that_lost_its_lease_cannot_write(repository, session_factory):
    async def scenario():
        document_id = await _add_document(session_factory)
        assert await repository.claim_next() == (document_id, 1)
        await _expire_lease(session_factory, document_id)
        assert await repository.requeue_stale(LEASE_SECONDS, MAX_ATTEMPTS) == 1

        # Requeued, not claimed again yet.
        assert await _write_everything(repository, document_id, 1) == [False, False, False]
        assert (await _load(session_factory, document_id)).status is IngestionStatus.PENDING

        # Claimed by another worker.
        assert await repository.claim_next() == (document_id, 2)
        assert await _write_everything(repository, document_id, 1) == [False, False, False]
        row = await _load(session_factory, document_id)
        assert row.status is IngestionStatus.PROCESSING
        assert (row.raw_text, row.summary, row.chunk_count, row.error_message) == (None, None, None, None)

        assert await repository.save_content(document_id, 2, raw_text="text", page_count=1, summary="short")
        assert await repository.mark_indexed(document_id, 2, chunk_count=4, token_count=40, error_message=None)

        # Finished: not even the worker that owned the document may write again.
        assert await _write_everything(repository, document_id, 2) == [False, False, False]
        row = await _load(session_factory, document_id)
        assert row.status is IngestionStatus.INDEXED
        assert (row.raw_text, row.page_count, row.summary) == ("text", 1, "short")
        assert (row.chunk_count, row.token_count, row.error_message) == (4, 40, None)
        assert row.indexed_at is not None
        assert row.processing_started_at is None

    run_async(scenario())


def test_mark_failed_records_the_error_and_ends_the_lease(repository, session_factory):
    async def scenario():
        document_id = await _add_document(session_factory)
        _, attempt = await repository.claim_next()
        assert await repository.mark_failed(document_id, attempt, "cannot read file")

        row = await _load(session_factory, document_id)
        assert row.status is IngestionStatus.FAILED
        assert row.error_message == "cannot read file"
        assert row.processing_started_at is None
        assert await repository.claim_next() is None

    run_async(scenario())


def test_save_content_without_a_summary_keeps_the_existing_one(repository, session_factory):
    async def scenario():
        document_id = await _add_document(session_factory, summary="from an earlier attempt")
        _, attempt = await repository.claim_next()
        assert await repository.save_content(document_id, attempt, raw_text="text", page_count=1, summary=None)
        assert (await _load(session_factory, document_id)).summary == "from an earlier attempt"

    run_async(scenario())


def test_get_reads_the_row_but_not_a_deleted_one(repository, session_factory):
    async def scenario():
        tenant_id = uuid.uuid4()
        document_id = await _add_document(session_factory, tenant_id=tenant_id)
        deleted = await _add_document(session_factory, deleted_at=func.now())

        record = await repository.get(document_id)
        assert record is not None
        assert (record.id, record.tenant_id, record.storage_key) == (document_id, tenant_id, "key")
        assert await repository.get(deleted) is None

    run_async(scenario())
