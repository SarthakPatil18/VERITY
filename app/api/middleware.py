"""Request guards that do not depend on a session.

Reject cross-site state-changing requests. A missing Sec-Fetch-Site header is
allowed. A present value other than same-origin or none is rejected. Origin is
not compared with Host, because a reverse proxy rewrites those.
"""

from __future__ import annotations

import logging

from starlette.responses import JSONResponse

from app.core.logging import log_event

logger = logging.getLogger(__name__)


class FetchSiteMiddleware:
    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] == "http" and scope["method"] in {"POST", "PUT", "PATCH", "DELETE"}:
            headers = {
                key.decode("latin-1").lower(): value.decode("latin-1")
                for key, value in scope["headers"]
            }
            site = headers.get("sec-fetch-site")
            if site is not None and site not in {"same-origin", "none"}:
                response = JSONResponse(
                    status_code=403,
                    content={
                        "error": {
                            "code": "cross_site_rejected",
                            "message": "Cross-site state-changing requests are rejected.",
                        }
                    },
                )
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)


class RequestSizeMiddleware:
    """Refuse a state-changing body that exceeds the cap.

    A declared Content-Length above the cap is rejected before the body is
    read. A missing or chunked length is still counted. The downstream app
    receives the body only when the total stays within the cap.
    """

    def __init__(self, app, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http" or scope["method"] not in {"POST", "PUT", "PATCH"}:
            await self.app(scope, receive, send)
            return
        headers = {key.lower(): value for key, value in scope["headers"]}
        raw = headers.get(b"content-length")
        if raw is not None:
            try:
                declared = int(raw.decode("latin-1"))
            except ValueError:
                declared = self.max_bytes + 1
            if declared > self.max_bytes:
                await _request_too_large(scope, receive, send)
                return
        chunks: list[bytes] = []
        total = 0
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            if message["type"] != "http.request":
                continue
            body = message.get("body", b"")
            total += len(body)
            if total > self.max_bytes:
                await _request_too_large(scope, receive, send)
                return
            chunks.append(body)
            if not message.get("more_body", False):
                break
        payload = b"".join(chunks)
        sent = False

        async def replay():
            nonlocal sent
            if not sent:
                sent = True
                return {"type": "http.request", "body": payload, "more_body": False}
            return await receive()

        await self.app(scope, replay, send)


async def _request_too_large(scope, receive, send) -> None:
    response = JSONResponse(
        status_code=413,
        content={
            "error": {
                "code": "request_too_large",
                "message": "The request body exceeds the configured limit.",
            }
        },
    )
    await response(scope, receive, send)


class UnhandledErrorMiddleware:
    """Turn an unexpected error into the public error shape.

    The handler logs the exception type only. It does not re-raise, so the
    server does not write the exception text into its error log.
    """

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        try:
            await self.app(scope, receive, send)
        except Exception as exc:
            log_event(
                logger,
                "unhandled_error",
                level=logging.ERROR,
                category="application_error",
                outcome="internal_error",
                exception_type=type(exc).__name__,
            )
            response = JSONResponse(
                status_code=500,
                content={
                    "error": {
                        "code": "internal_error",
                        "message": "An unexpected error occurred.",
                    }
                },
            )
            await response(scope, receive, send)
