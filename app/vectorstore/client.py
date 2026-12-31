from functools import lru_cache

import chromadb
from chromadb.api import ClientAPI

from app.core import settings


def create_chroma_client() -> ClientAPI:
    """`CHROMA_HOST` set: connect to a Chroma server. Empty: run the engine in this process.

    Several processes must not each open `CHROMA_PERSIST_DIRECTORY` with a PersistentClient:
    writes succeed, but the other processes keep searching their old in-memory index.
    """
    if not settings.CHROMA_HOST:
        return chromadb.PersistentClient(path=settings.CHROMA_PERSIST_DIRECTORY)
    # Raises ValueError if the server cannot be reached.
    client = chromadb.HttpClient(host=settings.CHROMA_HOST, port=settings.CHROMA_PORT)
    # chromadb 1.5.9 creates its httpx session with timeout=None and has no setting for it, so a
    # server that stops answering would hang the request forever. This is a private attribute:
    # tests/vectorstore/test_chroma_client.py fails if an upgrade moves it.
    client._server._session.timeout = settings.CHROMA_TIMEOUT_SECONDS
    return client


def chroma_location() -> str:
    """Where the data lives, for logs and scripts."""
    if settings.CHROMA_HOST:
        return f"http://{settings.CHROMA_HOST}:{settings.CHROMA_PORT}"
    return settings.CHROMA_PERSIST_DIRECTORY


class Chroma_db:
    def __init__(self) -> None:
        self.client = create_chroma_client()

@lru_cache
def get_chroma_db() -> Chroma_db:
    return Chroma_db()


def is_chroma_available() -> bool:
    """False while the Chroma server cannot be reached. Blocking: call it off the event loop."""
    try:
        get_chroma_db().client.heartbeat()
    except Exception:
        return False
    return True
