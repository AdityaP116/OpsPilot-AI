"""Postmortem generation service built strictly from stored DB data."""

import logging
import uuid
from datetime import datetime, timezone

from google import genai
from google.genai import types
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ConflictException
from app.models.incident import IncidentStatus
from app.models.postmortem import Postmortem
from app.repositories.incident_evidence_repository import IncidentEvidenceRepository
from app.repositories.investigation_repository import InvestigationRepository
from app.repositories.remediation_repository import RemediationRepository
from app.services.incident_service import IncidentService

logger = logging.getLogger(__name__)


def _fmt_ts(dt: datetime | None) -> str:
    return dt.isoformat() if dt is not None else "not recorded"


class PostmortemService:
    """Generates and persists postmortem reports for resolved incidents."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.incident_service = IncidentService(db)
        self.evidence_repo = IncidentEvidenceRepository(db)
        self.investigation_repo = InvestigationRepository(db)
        self.remediation_repo = RemediationRepository(db)

    def _generate_prevention(self, summary_context: str) -> str | None:
        """Call Gemini only for AI-suggested prevention follow-ups; return None on failure."""
        settings = get_settings()
        if not settings.gemini_api_key:
            return None
        try:
            client = genai.Client(api_key=settings.gemini_api_key)
            resp = client.models.generate_content(
                model=settings.gemini_model,
                contents=(
                    "Suggest 2-3 concise engineering prevention follow-ups for this incident:\n"
                    f"<untrusted_incident_data>\n{summary_context}\n</untrusted_incident_data>"
                ),
                config=types.GenerateContentConfig(temperature=0.2),
            )
            text = getattr(resp, "text", None)
            return text.strip() if text else None
        except Exception:
            logger.warning("Gemini prevention generation failed; falling back without Prevention.")
            return None

    def get_or_generate(self, incident_id: uuid.UUID, regenerate: bool = False) -> Postmortem:
        """Return existing postmortem or generate one if the incident is RESOLVED."""
        incident = self.incident_service.get_incident(incident_id)
        if incident.status != IncidentStatus.RESOLVED:
            raise ConflictException(
                message="Postmortem can only be generated for RESOLVED incidents."
            )

        existing = self.db.scalar(
            select(Postmortem).where(Postmortem.incident_id == incident.id)
        )
        if existing is not None and not regenerate:
            return existing

        evidence = self.evidence_repo.list_by_incident(incident.id)
        investigations = self.investigation_repo.list_by_incident(incident.id)
        remediations = self.remediation_repo.list_by_incident(incident.id)

        inv = investigations[0] if investigations else None
        rem = remediations[0] if remediations else None

        peak_err = max((e.error_rate_percent for e in evidence), default=None)
        peak_lat = max((e.avg_latency_ms for e in evidence), default=None)
        duration_sec = (
            int((incident.resolved_at - incident.started_at).total_seconds())
            if incident.resolved_at and incident.started_at
            else None
        )

        ver_ev = next(
            (
                e
                for e in reversed(evidence)
                if isinstance(e.telemetry_snapshot, dict)
                and e.telemetry_snapshot.get("event") == "post_remediation_verification"
            ),
            None,
        )
        ver_snap = ver_ev.telemetry_snapshot if ver_ev else {}

        prevention = self._generate_prevention(
            f"Title: {incident.title}\nRoot cause: {inv.root_cause_summary if inv else 'not recorded'}"
        )

        lines = [
            f"# Postmortem: {incident.incident_number} — {incident.title}",
            "",
            "## Summary",
            f"- **Service**: {incident.service_name}",
            f"- **Severity**: {incident.severity.value}",
            f"- **Status**: {incident.status.value}",
            "",
            "## Timeline",
            f"- **Detected**: {_fmt_ts(incident.detected_at)}",
            f"- **Investigation**: {_fmt_ts(inv.created_at if inv else None)}",
            f"- **Remediation Created**: {_fmt_ts(rem.created_at if rem else None)}",
            f"- **PR Opened**: {rem.pr_url if rem and rem.pr_url else 'not recorded'}",
            f"- **Verified / Resolved**: {_fmt_ts(incident.resolved_at)}",
            "",
            "## Impact",
            f"- **Peak Error Rate (%)**: {peak_err if peak_err is not None else 'not recorded'}",
            f"- **Peak Avg Latency (ms)**: {peak_lat if peak_lat is not None else 'not recorded'}",
            f"- **Duration (seconds)**: {duration_sec if duration_sec is not None else 'not recorded'}",
            "",
            "## Root Cause",
            inv.root_cause_summary if inv else "not recorded",
            "",
            "## Fix",
            f"- **PR**: {rem.pr_url if rem and rem.pr_url else 'not recorded'}",
            f"- **Target File**: {rem.target_file if rem else 'not recorded'}",
            "",
            "## Verification",
            f"- **Before Error Rate (%)**: {ver_snap.get('before_error_rate_percent', 'not recorded')}",
            f"- **After Error Rate (%)**: {ver_snap.get('after_error_rate_percent', 'not recorded')}",
            f"- **Before Avg Latency (ms)**: {ver_snap.get('before_avg_latency_ms', 'not recorded')}",
            f"- **After Avg Latency (ms)**: {ver_snap.get('after_avg_latency_ms', 'not recorded')}",
        ]

        if prevention:
            lines.extend(["", "## Prevention (AI-suggested follow-ups)", prevention])

        markdown = "\n".join(lines) + "\n"

        if existing is not None:
            existing.markdown = markdown
            existing.generated_at = datetime.now(timezone.utc)
            self.db.add(existing)
            self.db.commit()
            self.db.refresh(existing)
            return existing

        pm = Postmortem(incident_id=incident.id, markdown=markdown)
        self.db.add(pm)
        self.db.commit()
        self.db.refresh(pm)
        return pm
