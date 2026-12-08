"""Dataset registration contracts."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class DatasetIngestRequest(BaseModel):
    relative_path: str = Field(min_length=1, max_length=500)
    name: str = "CICIDS2017"
    source: str = "Canadian Institute for Cybersecurity CICIDS2017"
    version: str | None = None
    seed: int = 42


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
