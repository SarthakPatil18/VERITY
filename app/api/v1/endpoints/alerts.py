"""Alert registration. Responses never include a ground-truth label."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status

from app.api.deps import get_alert_service
from app.schemas.alert import AlertCreateRequest, AlertResponse
from app.services.alert_service import AlertService

router = APIRouter(prefix="/alerts")


@router.post("", response_model=AlertResponse, status_code=status.HTTP_201_CREATED)
def create_alert(
    body: AlertCreateRequest,
    service: AlertService = Depends(get_alert_service),
) -> AlertResponse:
    return service.create(body)


@router.get("/{alert_id}", response_model=AlertResponse)
def get_alert(alert_id: str, service: AlertService = Depends(get_alert_service)) -> AlertResponse:
    return service.get(alert_id)
