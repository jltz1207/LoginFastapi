"""The sources stored with an AI message: what the LLM was given, not what it really used."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.state import Chunk
from app.models.document import Document


def _document_id(chunk: Chunk) -> str | None:
    value = chunk.metadata.get("document_id")
    return str(value) if value else None


def _is_web_url(value: str) -> bool:
    return value.lower().startswith(("http://", "https://"))


def _unique_chunks(chunks: list[Chunk]) -> list[Chunk]:
    """MULTI_HOP joins the chunks of every hop, so the same chunk can come more than once."""
    seen: set[str] = set()
    unique = []
    for chunk in chunks:
        if chunk.chunk_id:
            if chunk.chunk_id in seen:
                continue
            seen.add(chunk.chunk_id)
        unique.append(chunk)
    return unique


def ids_without_filename(chunks: list[Chunk]) -> set[uuid.UUID]:
    """Documents whose file name has to be read from the database (GLOBAL already has it in `source`)."""
    ids = set()
    for chunk in chunks:
        document_id = _document_id(chunk)
        if document_id and not chunk.source:
            try:
                ids.add(uuid.UUID(document_id))
            except ValueError:
                continue
    return ids


async def fetch_filenames(
    db: AsyncSession,
    document_ids: set[uuid.UUID],
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    knowledge_base_id: uuid.UUID,
) -> dict[str, str]:
    """File names by document id. Ids outside the caller's tenant / user / knowledge base are left out."""
    stmt = select(Document.id, Document.filename).where(
        Document.id.in_(document_ids),
        Document.tenant_id == tenant_id,
        Document.user_id == user_id,
        Document.knowledge_base_id == knowledge_base_id,
        Document.deleted_at.is_(None),
    )
    return {str(row.id): row.filename for row in (await db.execute(stmt)).all()}


def build_sources(chunks: list[Chunk], sql_documents: list[dict], filenames: dict[str, str]) -> list[dict]:
    """One JSON-ready dict per source, shaped like `app.schemas.chats.ChatSource`."""
    sources = []
    for chunk in _unique_chunks(chunks):
        document_id = _document_id(chunk)
        sources.append(
            {
                "document_id": document_id,
                "filename": (chunk.source or filenames.get(document_id)) if document_id else None,
                "content": chunk.content,
                "url": chunk.source if not document_id and _is_web_url(chunk.source) else None,
            }
        )
    # METADATA answers from rows of `documents`: there is no text to show
    sources += [
        {"document_id": row.get("id"), "filename": row.get("filename"), "content": None, "url": None}
        for row in sql_documents
    ]
    return [{"number": number, **source} for number, source in enumerate(sources, start=1)]
