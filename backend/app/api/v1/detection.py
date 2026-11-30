"""Incident detection engine API endpoints."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.dependencies.auth import verify_api_key
from app.dependencies.database import get_db
from app.schemas.detection import DetectionEvaluateRequest, DetectionEvaluateResponse
from app.services.detection_service import DetectionService

router = APIRouter(prefix="/detection", tags=["Detection"], dependencies=[Depends(verify_api_key)])


@router.post(
    "/evaluate",
    response_model=DetectionEvaluateResponse,
    status_code=status.HTTP_200_OK,
    summary="Evaluate rolling-window telemetry against deterministic thresholds",
)
def evaluate_telemetry(
    payload: DetectionEvaluateRequest,
    db: Session = Depends(get_db),
) -> DetectionEvaluateResponse:
    """Run deterministic incident detection, suppression, recovery, and Gemini trigger."""
    service = DetectionService(db)
    return service.evaluate(payload)
