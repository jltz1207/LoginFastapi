from datetime import datetime
from typing import Optional
from uuid import UUID
from pydantic import BaseModel, ConfigDict

from app.models.asistantMessage import MsgStatusEnum, RoleEnum


class ChatSource(BaseModel):
    """Something the LLM was given to answer with. Fields a source does not have are null."""

    number: int
    document_id: Optional[str] = None
    filename: Optional[str] = None
    # Chunk, summary or web page text; null for METADATA, which only lists documents.
    content: Optional[str] = None
    # Web search results only.
    url: Optional[str] = None


class ChatMessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    knowledge_base_id: UUID
    sequence_number: int
    role: RoleEnum
    content: str
    status: MsgStatusEnum
    # Set on AI messages only.
    model: Optional[str] = None
    # Messages from before 2026-12-29 hold one formatted string ("Document 1: ...").
    sources: list[ChatSource] | str | None = None
    created_dt: Optional[datetime] = None


class ChatRequestModel(BaseModel):
    knowledge_base_id: UUID
    question: str

class ChatResponseModel(BaseModel):
    knowledge_base_id: UUID
    question: str
    answer: str
    source: list[str]
