"""Unhandled exceptions: generic 500 with a request id, one log entry, real app.main wiring."""

import asyncio
import logging
import socket
import traceback

import httpx
import pytest
import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.testclient import TestClient

import app.main
from app.middleware import error_handler, request_logger

SECRET = "postgresql://user:hunter2@db/prod"


@pytest.fixture
def api():
    """A small app with the same middleware, in the same order, as app.main."""
    api = FastAPI()
    for middleware in reversed(app.main.app.user_middleware):
        api.add_middleware(middleware.cls, *middleware.args, **middleware.kwargs)

    @api.get("/boom")
    async def boom():
        password = "local-" + "variable"  # noqa: F841 - must not be rendered by the logger
        raise RuntimeError(SECRET)

    @api.get("/teapot")
    async def teapot():
        raise HTTPException(status_code=418, detail="short and stout")

    @api.get("/items/{item_id}")
    async def item(item_id: int):
        return item_id

    @api.get("/stream")
    async def stream():
        async def body():
            yield "first"
            raise RuntimeError(SECRET)

        return StreamingResponse(body())

    return api


@pytest.fixture
def log(monkeypatch):
    """Collects (event, fields) from both middleware loggers."""
    entries = []

    class Recorder:
        def _record(self, event, **fields):
            entries.append((event, fields))

        info = _record

        def exception(self, event, **fields):
            self._record(event, exception=traceback.format_exc(), **fields)

    monkeypatch.setattr(error_handler, "logger", Recorder())
    monkeypatch.setattr(request_logger, "logger", Recorder())
    return entries


def test_app_main_registers_both_middlewares_with_the_logger_outermost():
    classes = [middleware.cls for middleware in app.main.app.user_middleware]
    assert classes.index(request_logger.RequestLoggerMiddleware) < classes.index(
        error_handler.UnhandledErrorMiddleware
    )


def test_unhandled_error_returns_a_generic_body_with_the_request_id(api, log):
    # raise_server_exceptions stays on: nothing may reach the server, or uvicorn logs it again.
    response = TestClient(api).get("/boom", headers={"X-Request-ID": "req-1"})

    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error", "request_id": "req-1"}
    assert response.headers["X-Request-ID"] == "req-1"


def test_a_generated_request_id_is_the_same_in_body_and_header(api, log):
    response = TestClient(api).get("/boom")

    assert response.json()["request_id"]
    assert response.json()["request_id"] == response.headers["X-Request-ID"]


def test_unhandled_error_is_logged_once_with_its_details(api, log):
    TestClient(api).get("/boom")

    assert [event for event, _ in log] == ["request.started", "request.unhandled_error", "request.finished"]
    assert SECRET in log[1][1]["exception"]
    assert log[2][1]["status_code"] == 500


def test_the_rendered_log_has_no_local_variables(api, capsys):
    app.main.setup_logging()
    stream = logging.StreamHandler()
    stream.setFormatter(_app_formatter())
    error_logger = logging.getLogger("app.middleware.error_handler")
    error_logger.addHandler(stream)
    try:
        TestClient(api).get("/boom")
    finally:
        error_logger.removeHandler(stream)

    output = capsys.readouterr().err
    assert "RuntimeError" in output
    assert "local-variable" not in output


def _app_formatter():
    import structlog

    return next(
        handler.formatter
        for handler in logging.getLogger().handlers
        if isinstance(handler.formatter, structlog.stdlib.ProcessorFormatter)
    )


def test_http_exception_and_validation_error_are_unchanged(api, log):
    client = TestClient(api)

    teapot = client.get("/teapot")
    assert (teapot.status_code, teapot.json()) == (418, {"detail": "short and stout"})

    invalid = client.get("/items/abc")
    assert invalid.status_code == 422
    assert invalid.json()["detail"][0]["loc"] == ["path", "item_id"]

    assert teapot.headers["X-Request-ID"] and invalid.headers["X-Request-ID"]
    assert "request.unhandled_error" not in [event for event, _ in log]


def test_error_after_the_response_started_cuts_the_connection(api, log):
    """On a real server: the client must not mistake a broken stream for a complete one."""

    async def run():
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            url = f"http://127.0.0.1:{sock.getsockname()[1]}/stream"
            server = uvicorn.Server(uvicorn.Config(api, lifespan="off", log_config=None))
            task = asyncio.create_task(server.serve(sockets=[sock]))
            try:
                while not server.started:
                    await asyncio.sleep(0.01)
                async with httpx.AsyncClient(trust_env=False) as client:
                    with pytest.raises(httpx.RemoteProtocolError):
                        await client.get(url)
            finally:
                server.should_exit = True
                await task

    asyncio.run(run())

    errors = [fields for event, fields in log if event == "request.unhandled_error"]
    assert len(errors) == 1
    assert errors[0]["response_started"] is True
