"""Reject cross-site state-changing requests.

A missing Sec-Fetch-Site header is allowed. A present value other than
same-origin or none is rejected. Origin is not compared with Host, because a
reverse proxy rewrites those.
"""

from __future__ import annotations

from starlette.responses import JSONResponse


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
