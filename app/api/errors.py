"""Consistent JSON errors. Unexpected exceptions do not leak their text."""

from __future__ import annotations

import logging

from fastapi import FastAPI
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import OperationalError
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.core.exceptions import VerityError
from app.core.logging import log_event

logger = logging.getLogger(__name__)

_HTTP_CODES = {
    400: "invalid_request",
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    413: "request_too_large",
    422: "invalid_request",
}


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(VerityError)
    async def verity_error(_request: Request, exc: VerityError) -> JSONResponse:
        body: dict = {"code": exc.code, "message": exc.message}
        if exc.report:
            body["report"] = exc.report
        return JSONResponse(status_code=exc.status_code, content={"error": body})

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
        details = []
        for item in exc.errors():
            details.append(
                jsonable_encoder({key: value for key, value in item.items() if key != "input"})
            )
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "invalid_request",
                    "message": "Request validation failed.",
                    "details": details,
                }
            },
        )

    @app.exception_handler(HTTPException)
    async def http_error(_request: Request, exc: HTTPException) -> JSONResponse:
        message = (
            exc.detail
            if isinstance(exc.detail, str) and exc.detail.strip()
            else ("The request could not be completed.")
        )
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": _HTTP_CODES.get(exc.status_code, "http_error"),
                    "message": message[:300],
                }
            },
        )

    @app.exception_handler(OperationalError)
    async def database_error(_request: Request, exc: OperationalError) -> JSONResponse:
        log_event(
            logger,
            "database_error",
            level=logging.ERROR,
            category="application_error",
            outcome="database_unavailable",
            exception_type=type(exc).__name__,
        )
        return JSONResponse(
            status_code=503,
            content={
                "error": {
                    "code": "database_unavailable",
                    "message": "The database could not complete the request.",
                }
            },
        )
