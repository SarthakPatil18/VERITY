"""Shared API shapes."""

from __future__ import annotations

from pydantic import BaseModel, Field


class ErrorBody(BaseModel):
    code: str
    message: str
    details: list[dict] | None = None
    report: dict | None = None


class ErrorResponse(BaseModel):
    error: ErrorBody


class HealthResponse(BaseModel):
    status: str
    version: str
    environment: str
    database: str


class LivenessResponse(BaseModel):
    status: str
    version: str


class Page(BaseModel):
    total: int
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)
