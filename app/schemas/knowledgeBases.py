
from datetime import datetime
from typing import Annotated, Optional
from uuid import UUID

from pydantic import BaseModel, StringConstraints

# model create form
class KnowledgeBaseCreateRequest(BaseModel):
    # user_id, handle by session
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]

class KnowledgeBaseCreateResponse(BaseModel):
    id: UUID # Automatically validates that the client sent a real UUID string
    tenant_id:UUID
    user_id:UUID
    title:str
    status:str #enum to str
    last_message_at: Optional[datetime]
    created_dt: Optional[datetime]
    modified_dt: Optional[datetime]
    deleted_at: Optional[datetime]
    class Config:
        from_attributes = True  # Allows conversion from SQLAlchemy models
