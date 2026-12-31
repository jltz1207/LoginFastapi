"""create_chroma_client(): which client the settings select, and the HTTP timeout."""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import pytest

from app.core import settings
from app.vectorstore import client as chroma_client


class _StallingChroma(BaseHTTPRequestHandler):
    """Answers the requests HttpClient() makes on connect, then never answers a heartbeat."""

    released = threading.Event()

    def do_GET(self):
        if self.path.endswith("/heartbeat"):
            self.released.wait(5)
            return
        if self.path.endswith("/auth/identity"):
            body = {"user_id": "", "tenant": "default_tenant", "databases": ["default_database"]}
        elif "/databases/" in self.path:
            body = {"id": "00000000-0000-0000-0000-000000000000", "name": "default_database", "tenant": "default_tenant"}
        else:
            body = {"name": "default_tenant"}
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


@pytest.fixture
def stalling_server():
    _StallingChroma.released.clear()
    server = ThreadingHTTPServer(("127.0.0.1", 0), _StallingChroma)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server.server_port
    _StallingChroma.released.set()
    server.shutdown()
    server.server_close()


def test_without_a_host_the_engine_runs_in_this_process(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "CHROMA_HOST", "")
    monkeypatch.setattr(settings, "CHROMA_PERSIST_DIRECTORY", str(tmp_path / "db"))

    client = chroma_client.create_chroma_client()

    assert client.get_settings().is_persistent
    assert (tmp_path / "db" / "chroma.sqlite3").exists()
    assert chroma_client.chroma_location() == str(tmp_path / "db")


def test_with_a_host_a_stalled_server_times_out(monkeypatch, tmp_path, stalling_server):
    monkeypatch.setattr(settings, "CHROMA_HOST", "127.0.0.1")
    monkeypatch.setattr(settings, "CHROMA_PORT", stalling_server)
    monkeypatch.setattr(settings, "CHROMA_TIMEOUT_SECONDS", 0.3)
    monkeypatch.setattr(settings, "CHROMA_PERSIST_DIRECTORY", str(tmp_path / "db"))

    client = chroma_client.create_chroma_client()
    start = time.monotonic()
    with pytest.raises(httpx.TimeoutException):
        client.heartbeat()

    assert time.monotonic() - start < 3
    assert not (tmp_path / "db").exists()  # nothing is opened locally
    assert chroma_client.chroma_location() == f"http://127.0.0.1:{stalling_server}"


def test_availability_follows_the_heartbeat(monkeypatch):
    class _Client:
        def __init__(self, error=None):
            self.error = error

        def heartbeat(self):
            if self.error:
                raise self.error
            return 1

    class _Db:
        def __init__(self, client):
            self.client = client

    monkeypatch.setattr(chroma_client, "get_chroma_db", lambda: _Db(_Client()))
    assert chroma_client.is_chroma_available() is True

    monkeypatch.setattr(chroma_client, "get_chroma_db", lambda: _Db(_Client(httpx.ConnectError("refused"))))
    assert chroma_client.is_chroma_available() is False
