from datetime import datetime
from typing import Any, Optional
from uuid import UUID
from pydantic import BaseModel, ConfigDict

from app.models.asistantMessage import MsgStatusEnum, RoleEnum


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
    # Stored by POST /chat as one formatted string ("Document 1: ..."); JSON column, so typed loosely.
    sources: Any = None
    created_dt: Optional[datetime] = None


class ChatRequestModel(BaseModel):
    knowledge_base_id: UUID
    question: str

class ChatResponseModel(BaseModel):
    knowledge_base_id: UUID
    question: str
    answer: str
    source: list[str]
