"""Dataset registration contracts."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class DatasetIngestRequest(BaseModel):
    relative_path: str = Field(min_length=1, max_length=500)
    name: str = Field(default="CICIDS2017", min_length=1, max_length=200)
    source: str = Field(default="Canadian Institute for Cybersecurity CICIDS2017", max_length=300)
    version: str | None = Field(default=None, max_length=64)
    seed: int = Field(default=42, ge=0, le=2_147_483_647)


class DatasetResponse(BaseModel):
    dataset_id: str
    name: str
    version: str
    source: str
    status: str
    content_hash: str
    split_strategy: str
    created_at: datetime
    updated_at: datetime
    metadata: dict


class DatasetListResponse(BaseModel):
    items: list[DatasetResponse]
    total: int
    limit: int
    offset: int
