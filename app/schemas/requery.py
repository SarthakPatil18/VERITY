"""Structured re-query requests. The controller is the only component that executes them."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class RequeryRequest(BaseModel):
    action: Literal["same_source_ip", "same_destination_ip"]
    information_gap: str
    reason: str
    max_records: int = Field(default=50, ge=1, le=500)
