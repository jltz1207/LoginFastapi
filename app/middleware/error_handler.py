"""
ASGI middleware that handles every exception no route or exception handler dealt with
(HTTPException and request validation errors are answered further in, by FastAPI itself).

The client gets a fixed 500 body plus the request_id; the details go to the log only.

Why not `@app.exception_handler(Exception)`: Starlette runs that handler in
ServerErrorMiddleware, outside every other middleware, and re-raises afterwards. The
response would have no X-Request-ID and uvicorn would log the same traceback again.
"""
import traceback

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.logging import get_logger

logger = get_logger(__name__)

INTERNAL_ERROR_DETAIL = "Internal server error"


class UnhandledErrorMiddleware:
    """Must run inside RequestLoggerMiddleware, which sets `request.state.request_id`."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        response_started = False

        async def track_start(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, receive, track_start)
        except Exception:
            # Pass the traceback as text: with exc_info the console renderer (rich) also
            # prints the local variables of every frame, such as a plain-text password.
            logger.error(
                "request.unhandled_error",
                method=scope["method"],
                path=scope["path"],
                response_started=response_started,
                exception=traceback.format_exc(),
            )
            if response_started:
                # The status line is already sent. Returning without the final body chunk
                # makes the server drop the connection, so the client sees a cut-off response.
                return
            response = JSONResponse(
                status_code=500,
                content={
                    "detail": INTERNAL_ERROR_DETAIL,
                    "request_id": scope.get("state", {}).get("request_id"),
                },
            )
            await response(scope, receive, send)
