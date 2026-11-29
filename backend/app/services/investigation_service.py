"""AI-powered root-cause investigation service using Gemini."""

import json
import logging
import uuid

from google import genai
from google.genai import types
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppException
from app.models.incident import Incident, IncidentStatus
from app.models.investigation import Investigation
from app.repositories.investigation_repository import InvestigationRepository
from app.schemas.incident import IncidentUpdate
from app.services.incident_service import IncidentService

logger = logging.getLogger(__name__)


class _GeminiDiagnosisOutput(BaseModel):
    """Structured output schema requested from Gemini."""

    root_cause_summary: str = Field(..., description="Concise root-cause analysis.")
    suggested_remediation: str = Field(..., description="Actionable remediation steps.")
    confidence_score: float = Field(..., ge=0.0, le=1.0, description="Confidence between 0 and 1.")


class GeminiInvestigationService:
    """Orchestrates AI root-cause analysis for an incident."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.incident_service = IncidentService(db)
        self.investigation_repo = InvestigationRepository(db)

    def _build_prompt(self, incident: Incident) -> str:
        """Build a focused prompt from incident metadata."""
        return (
            "You are an expert Site Reliability Engineer. Analyze this software incident and "
            "provide a concise root-cause summary, actionable remediation steps, and a confidence score.\n\n"
            f"Incident Number: {incident.incident_number}\n"
            f"Title: {incident.title}\n"
            f"Service: {incident.service_name}\n"
            f"Severity: {incident.severity.value}\n"
            f"Source: {incident.source}\n"
            f"Error Rate: {incident.error_rate}\n"
            f"Affected Requests: {incident.affected_requests}\n"
            f"Description: {incident.description or 'N/A'}\n"
        )

    def _call_gemini(self, prompt: str) -> tuple[str, _GeminiDiagnosisOutput]:
        """Call Gemini API and return (model_name, parsed_diagnosis)."""
        settings = get_settings()
        if not settings.gemini_api_key:
            raise AppException(
                message="GEMINI_API_KEY is not configured.",
                status_code=503,
            )

        client = genai.Client(api_key=settings.gemini_api_key)
        response = client.models.generate_content(
            model=settings.gemini_model,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=_GeminiDiagnosisOutput,
                temperature=0.2,
            ),
        )
        data = json.loads(response.text)
        return settings.gemini_model, _GeminiDiagnosisOutput.model_validate(data)

    def investigate_incident(self, incident_id: uuid.UUID) -> Investigation:
        """Run AI investigation on an incident and persist the result."""
        incident = self.incident_service.get_incident(incident_id)

        if incident.status == IncidentStatus.DETECTED:
            incident = self.incident_service.update_incident_status(
                incident.id,
                IncidentUpdate(status=IncidentStatus.INVESTIGATING),
            )

        try:
            prompt = self._build_prompt(incident)
            model_name, diagnosis = self._call_gemini(prompt)
        except AppException:
            raise
        except Exception as exc:
            logger.exception("Gemini investigation failed for incident %s", incident.id)
            if incident.status == IncidentStatus.INVESTIGATING:
                self.incident_service.update_incident_status(
                    incident.id,
                    IncidentUpdate(status=IncidentStatus.FAILED),
                )
            raise AppException(
                message=f"AI investigation failed: {exc}",
                status_code=502,
            ) from exc

        investigation = Investigation(
            incident_id=incident.id,
            model_name=model_name,
            root_cause_summary=diagnosis.root_cause_summary,
            suggested_remediation=diagnosis.suggested_remediation,
            confidence_score=diagnosis.confidence_score,
        )
        saved = self.investigation_repo.create_investigation(investigation)

        if incident.status == IncidentStatus.INVESTIGATING:
            self.incident_service.update_incident_status(
                incident.id,
                IncidentUpdate(status=IncidentStatus.DIAGNOSED),
            )

        return saved

    def list_investigations(self, incident_id: uuid.UUID) -> list[Investigation]:
        """List all investigations for a given incident."""
        self.incident_service.get_incident(incident_id)
        return self.investigation_repo.list_by_incident(incident_id)
