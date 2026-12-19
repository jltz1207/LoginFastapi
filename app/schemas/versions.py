from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


class VersionResponse(BaseModel):
  # Mirrors app/models/version.py. deleted_at is internal and not returned.
  id: int
  version: str
  created_dt: Optional[datetime] = None
  created_by: Optional[str] = None
  modified_dt: Optional[datetime] = None
  modified_by: Optional[str] = None
  model_config = ConfigDict(from_attributes=True)
