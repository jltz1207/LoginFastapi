"""Delete a document or a whole knowledge base.

Rows are soft-deleted (`deleted_at`), like everywhere else in the schema. The data built
from them is removed for real: Chroma chunks, stored files and, for a knowledge base, the
checkpointer thread that holds its chat history.

The rows are committed first, then the data is removed. If removing fails, the DELETE
fails, and calling it again removes the rest: a row that is already soft-deleted still
goes through the removal step, so DELETE is idempotent.

A document the ingestion worker is processing cannot be deleted (409). The worker would
write its chunks after the removal step, and they would stay searchable.
"""

import asyncio
import uuid
from dataclasses import dataclass

from fastapi import HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.persistence.client import get_checkpointer
from app.agent.runtime_config import get_thread_id
from app.core.logging import get_logger
from app.core.storage.fileStorage import delete_file
from app.models import User
from app.models.asistantKnowledgeBase import AsistantKnowledgeBase, KbStatusEnum
from app.models.asistantMessage import AsistantMessage
from app.models.document import Document, IngestionStatus
from app.vectorstore.StoreIndexer import get_vector_store_indexer

logger = get_logger(__name__)

DOCUMENT_PROCESSING_DETAIL = "Document is being processed. Delete it after it is INDEXED or FAILED."
KNOWLEDGE_BASE_PROCESSING_DETAIL = (
    "A document in this knowledge base is being processed. Delete it after ingestion finishes."
)


@dataclass(frozen=True)
class _StoredFile:
    bucket: str
    key: str


def _to_uuid(value: uuid.UUID | str, not_found: str) -> uuid.UUID:
    try:
        return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=not_found)


async def _delete_thread(thread_id: str) -> None:
    await get_checkpointer().adelete_thread(thread_id)


async def _remove_files(files: list[_StoredFile]) -> None:
    for stored in files:
        await asyncio.to_thread(delete_file, stored.bucket, stored.key)


async def delete_document(db: AsyncSession, document_id: uuid.UUID | str, current_user: User) -> None:
    doc_id = _to_uuid(document_id, "Document not found.")
    owned = (
        Document.id == doc_id,
        Document.tenant_id == current_user.tenant_id,
        Document.user_id == current_user.id,
    )
    # Soft-deleted rows included, so a retried DELETE can finish an earlier failed removal.
    doc = (await db.execute(select(Document).where(*owned))).scalars().first()
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    # Copied before commit, which expires `doc`.
    tenant_id, user_id = str(doc.tenant_id), str(doc.user_id)
    knowledge_base_id = str(doc.knowledge_base_id)
    stored = _StoredFile(doc.storage_bucket, doc.storage_key)

    if doc.deleted_at is None:
        # One statement, so it cannot interleave with the worker's claim (PENDING -> PROCESSING):
        # either the worker claimed the row first and nothing matches here, or this marks it
        # deleted and the claim query (which skips deleted rows) no longer sees it.
        result = await db.execute(
            update(Document)
            .where(*owned, Document.deleted_at.is_(None), Document.status != IngestionStatus.PROCESSING)
            .values(deleted_at=func.now())
        )
        if result.rowcount != 1:
            await db.rollback()
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=DOCUMENT_PROCESSING_DETAIL)
        await db.commit()

    await asyncio.to_thread(
        get_vector_store_indexer().delete_document_chunks, tenant_id, user_id, knowledge_base_id, str(doc_id)
    )
    await _remove_files([stored])
    logger.info("document.deleted", document_id=str(doc_id), knowledge_base_id=knowledge_base_id)


async def delete_knowledge_base(db: AsyncSession, knowledge_base_id: uuid.UUID | str, current_user: User) -> None:
    kb_id = _to_uuid(knowledge_base_id, "Knowledge base not found")
    kb = (
        await db.execute(
            select(AsistantKnowledgeBase).where(
                AsistantKnowledgeBase.id == kb_id,
                AsistantKnowledgeBase.tenant_id == current_user.tenant_id,
                AsistantKnowledgeBase.user_id == current_user.id,
            )
        )
    ).scalars().first()
    if kb is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Knowledge base not found")

    tenant_id, user_id = kb.tenant_id, kb.user_id
    docs_in_kb = (
        Document.knowledge_base_id == kb_id,
        Document.tenant_id == tenant_id,
        Document.user_id == user_id,
    )

    if kb.deleted_at is None:
        await db.execute(
            update(Document)
            .where(*docs_in_kb, Document.deleted_at.is_(None), Document.status != IngestionStatus.PROCESSING)
            .values(deleted_at=func.now())
        )
        # Whatever is still live here is PROCESSING: the worker owns it, so keep everything.
        still_live = (
            await db.execute(select(func.count()).select_from(Document).where(*docs_in_kb, Document.deleted_at.is_(None)))
        ).scalar_one()
        if still_live:
            await db.rollback()
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=KNOWLEDGE_BASE_PROCESSING_DETAIL)

        await db.execute(
            update(AsistantMessage)
            .where(
                AsistantMessage.knowledge_base_id == kb_id,
                AsistantMessage.tenant_id == tenant_id,
                AsistantMessage.user_id == user_id,
                AsistantMessage.deleted_at.is_(None),
            )
            .values(deleted_at=func.now())
        )
        await db.execute(
            update(AsistantKnowledgeBase)
            .where(AsistantKnowledgeBase.id == kb_id)
            .values(deleted_at=func.now(), status=KbStatusEnum.DELETED)
        )
        await db.commit()

    files = [
        _StoredFile(bucket, key)
        for bucket, key in (
            await db.execute(select(Document.storage_bucket, Document.storage_key).where(*docs_in_kb))
        ).all()
    ]
    await asyncio.to_thread(
        get_vector_store_indexer().delete_knowledge_base_chunks, str(tenant_id), str(user_id), str(kb_id)
    )
    await _remove_files(files)
    await _delete_thread(get_thread_id(user_id, kb_id))
    logger.info("knowledge_base.deleted", knowledge_base_id=str(kb_id), document_count=len(files))
