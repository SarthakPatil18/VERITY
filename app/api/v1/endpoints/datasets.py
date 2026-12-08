"""Dataset registration. Ingest is synchronous; there is no background job."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import get_dataset_service
from app.schemas.dataset import DatasetIngestRequest, DatasetListResponse, DatasetResponse
from app.services.dataset_service import DatasetService

router = APIRouter(prefix="/datasets")


@router.get("", response_model=DatasetListResponse)
def list_datasets(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=100_000),
    service: DatasetService = Depends(get_dataset_service),
) -> DatasetListResponse:
    items, total = service.list(limit, offset)
    return DatasetListResponse(items=items, total=total, limit=limit, offset=offset)


@router.post(
    "/{dataset_id}/ingest", response_model=DatasetResponse, status_code=status.HTTP_201_CREATED
)
def ingest_dataset(
    dataset_id: str,
    body: DatasetIngestRequest,
    service: DatasetService = Depends(get_dataset_service),
) -> DatasetResponse:
    """Register `dataset_id` from the CSVs at `relative_path`.

    The path is a directory or a `.csv` file inside `VERITY_DATA_DIR`. The
    server does not accept a multipart upload. The id in the path is the id
    that is stored.
    """
    return service.ingest(
        dataset_id=dataset_id,
        relative_path=body.relative_path,
        name=body.name,
        source=body.source,
        version=body.version,
        seed=body.seed,
    )


@router.get("/{dataset_id}/status", response_model=DatasetResponse)
def dataset_status(
    dataset_id: str,
    service: DatasetService = Depends(get_dataset_service),
) -> DatasetResponse:
    return service.get(dataset_id)
