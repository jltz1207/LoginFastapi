"""
ASGI middleware that:
  1. Clears structlog context vars at the start of every request
     (prevents context leaking across async tasks that reuse workers).
  2. Injects a unique request_id — taken from the incoming X-Request-ID
     header when present, otherwise a fresh UUID4. It is bound to the log
     context and stored in `request.state.request_id`.
  3. Logs request start / finish with method, path, status code, and
     wall-clock duration in milliseconds. "Finish" is when the whole body
     has been sent, so for a stream it includes the streaming time.
  4. Echoes the request_id back in the X-Request-ID response header so
     clients can correlate logs with their own traces.

Unhandled exceptions are logged and answered by UnhandledErrorMiddleware, which runs
inside this one. This is a plain ASGI middleware, not a BaseHTTPMiddleware, because the
latter would end a stream that broke half-way as if it were complete.
"""
import time
import uuid

import structlog
from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.logging import get_logger

logger = get_logger(__name__)


class RequestLoggerMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # Always start with a clean slate — crucial for async worker reuse.
        structlog.contextvars.clear_contextvars()

        request_id = Headers(scope=scope).get("X-Request-ID") or str(uuid.uuid4())
        structlog.contextvars.bind_contextvars(request_id=request_id)
        scope.setdefault("state", {})["request_id"] = request_id

        method, path = scope["method"], scope["path"]
        client = scope.get("client")
        status_code = None

        async def send_with_request_id(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                MutableHeaders(scope=message)["X-Request-ID"] = request_id
            await send(message)

        start = time.perf_counter()
        logger.info(
            "request.started",
            method=method,
            path=path,
            client=client[0] if client else None,
        )

        await self.app(scope, receive, send_with_request_id)

        logger.info(
            "request.finished",
            method=method,
            path=path,
            status_code=status_code,
            duration_ms=round((time.perf_counter() - start) * 1000, 2),
        )
