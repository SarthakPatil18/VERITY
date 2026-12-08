"""Run and read an investigation. The route does not contain the policy."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status

from app.api.deps import get_investigation_service
from app.schemas.investigation import InvestigationCreateRequest, InvestigationRecord
from app.services.investigation_service import InvestigationService

router = APIRouter(prefix="/investigations")


@router.post("", response_model=InvestigationRecord, status_code=status.HTTP_201_CREATED)
def create_investigation(
    body: InvestigationCreateRequest,
    service: InvestigationService = Depends(get_investigation_service),
) -> InvestigationRecord:
    return service.run(
        alert_id=body.alert_id,
        model_id=body.model_id,
        condition=body.condition,
        generate_explanation=body.generate_explanation,
    )


@router.get("/{investigation_id}", response_model=InvestigationRecord)
def get_investigation(
    investigation_id: str,
    service: InvestigationService = Depends(get_investigation_service),
) -> InvestigationRecord:
    return service.get(investigation_id)
