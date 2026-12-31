"""StoreIndexer against a real `chroma run` server on localhost, with a fake embedding."""

import os
import socket
import subprocess
import sys
import time
import urllib.request

import chromadb
import httpx
import pytest
from langchain_core.documents import Document
from langchain_core.embeddings import DeterministicFakeEmbedding

from app.core import settings
from app.vectorstore.client import create_chroma_client
from app.vectorstore.collection_manager import Collection_manager, vector_partition_strategy
from app.vectorstore.StoreIndexer import StoreIndexer

# The size of gemini-embedding-001, so requests are as large as in production.
DIMENSIONS = 3072
SERVER_CODE = "import sys; from chromadb.cli.cli import app; sys.argv = ['chroma', 'run', *sys.argv[1:]]; app()"


class ChromaServer:
    def __init__(self, path):
        self.path = path
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.process = None

    def start(self):
        self.process = subprocess.Popen(
            [sys.executable, "-c", SERVER_CODE, "--path", str(self.path), "--host", "127.0.0.1", "--port", str(self.port)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        deadline = time.monotonic() + 30
        while True:
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{self.port}/api/v2/heartbeat", timeout=2)
                return
            except OSError:
                if time.monotonic() > deadline or self.process.poll() is not None:
                    self.stop()
                    raise RuntimeError("chroma server did not start")
                time.sleep(0.1)

    def stop(self):
        if self.process is None:
            return
        if os.name == "nt":
            # A virtualenv's python.exe is a launcher: kill the interpreter it started as well.
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(self.process.pid)], capture_output=True)
        else:
            self.process.terminate()
        self.process.wait(10)
        self.process = None


@pytest.fixture
def server(tmp_path, monkeypatch):
    chroma = ChromaServer(tmp_path / "db")
    monkeypatch.setattr(settings, "CHROMA_HOST", "127.0.0.1")
    monkeypatch.setattr(settings, "CHROMA_PORT", chroma.port)
    yield chroma
    chroma.stop()


def _indexer(client) -> StoreIndexer:
    return StoreIndexer(
        collection_manager=Collection_manager(
            client=client,
            embedding_function=DeterministicFakeEmbedding(size=DIMENSIONS),
            partition_strategy=vector_partition_strategy.ONE_TENANT_ONE_COLLECTION,
        )
    )


def _add(indexer, tenant, user, document_id, texts):
    indexer.add_documents(
        [Document(page_content=text) for text in texts],
        tenant_id=tenant,
        user_id=user,
        metadata={"tenant_id": tenant, "user_id": user, "knowledge_base_id": "kb", "document_id": document_id},
        ids=[f"{document_id}:{i}" for i in range(len(texts))],
    )


def test_server_serves_data_written_by_a_persistent_client(server):
    # Upgrade path: the server takes over the directory the API used to open itself.
    local = chromadb.PersistentClient(path=str(server.path))
    _add(_indexer(local), "t1", "u1", "d1", ["annual leave", "sick leave"])
    local.close()

    server.start()
    indexer = _indexer(create_chroma_client())

    assert [d.page_content for d in indexer.get_dense_retriever("t1", "u1", "kb", top_k=1).invoke("sick leave")] == ["sick leave"]
    assert len(indexer.get_all_documents_in_kb("t1", "u1", "kb")) == 2
    assert indexer.get_all_documents_in_kb("t1", "u2", "kb") == []


def test_large_document_restart_and_delete(server):
    server.start()
    indexer = _indexer(create_chroma_client())
    # In one request this is rejected with "Payload too large".
    _add(indexer, "t1", "u1", "big", [f"chunk {i} " + "x" * 990 for i in range(3000)])
    _add(indexer, "t1", "u1", "small", ["sick leave"])
    assert len(indexer.get_all_documents_in_kb("t1", "u1", "kb")) == 3001

    server.stop()
    with pytest.raises(httpx.TransportError):  # what process_document() retries on
        indexer.delete_document_chunks("t1", "u1", "kb", "big")
    server.start()

    indexer.delete_document_chunks("t1", "u1", "kb", "big")  # same cached handle
    assert [d.page_content for d in indexer.get_all_documents_in_kb("t1", "u1", "kb")] == ["sick leave"]
