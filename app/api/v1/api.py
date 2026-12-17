from fastapi import APIRouter, Depends, HTTPException
from app.api.v1.endpoints import chats, knowledgeBases, users
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.logging import get_logger
from app.db.session import get_db
from sqlalchemy import select
from app.models import Version
import os

logger = get_logger(__name__)

api_router = APIRouter()
api_router.include_router(users.router, prefix="/users", tags=["Users"])
api_router.include_router(knowledgeBases.router, prefix="/knowledgeBases", tags=["KnowledgeBases"])
api_router.include_router(chats.router, prefix="/chats", tags=["Chats"])

@api_router.get("/healthcheck")
async def healthcheck(db: AsyncSession = Depends(get_db)):
  try:
    ver = (await db.execute(select(Version).order_by(Version.id.desc()))).scalars().first()
  except Exception as exc:
    # Unauthenticated route: the cause goes to the log, never to the caller.
    logger.exception("healthcheck.failed")
    raise HTTPException(status_code=500, detail="Internal server error") from exc
  if ver is None:
    raise HTTPException(status_code=404, detail="Version not found")
  # Mapped by hand: the columns are created_dt / modified_dt and may be NULL, which
  # VersionResponse does not accept.
  return {
    "id": ver.id,
    "version": ver.version,
    "created_at": ver.created_dt,
    "updated_at": ver.modified_dt,
    "env": os.getenv("APP_ENV", "dev"),
  }
