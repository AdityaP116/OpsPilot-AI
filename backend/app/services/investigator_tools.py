"""Read-only investigation tools for the tool-calling investigator."""

import json
import subprocess
import uuid
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.repositories.incident_evidence_repository import IncidentEvidenceRepository

MAX_TOOL_RESULT_BYTES = 4000


def _truncate(text: str, limit: int = MAX_TOOL_RESULT_BYTES) -> str:
    """Truncate tool output to a bounded byte/char limit."""
    return text[:limit] if len(text) > limit else text


class InvestigatorToolbox:
    """Bounded, read-only tools scoped to a single incident."""

    def __init__(self, db: Session, incident_id: uuid.UUID, repo_root: Path | None = None) -> None:
        self.db = db
        self.incident_id = incident_id
        self.evidence_repo = IncidentEvidenceRepository(db)
        self.repo_root = repo_root or Path(__file__).resolve().parents[3]

    def query_incident_evidence(self) -> str:
        """Return persisted telemetry and log evidence for the incident."""
        items = self.evidence_repo.list_by_incident(self.incident_id)
        payload = [
            {
                "id": str(e.id),
                "service_name": e.service_name,
                "sample_count": e.sample_count,
                "error_rate_percent": e.error_rate_percent,
                "avg_latency_ms": e.avg_latency_ms,
                "telemetry_snapshot": e.telemetry_snapshot,
                "created_at": e.created_at.isoformat(),
            }
            for e in items
        ]
        return _truncate(json.dumps(payload))

    def query_metrics(self, window: int = 300) -> str:
        """Return metric summary from persisted incident evidence within window seconds."""
        items = self.evidence_repo.list_by_incident(self.incident_id)
        metrics = [
            {
                "window_seconds": window,
                "error_rate_percent": e.error_rate_percent,
                "avg_latency_ms": e.avg_latency_ms,
                "sample_count": e.sample_count,
            }
            for e in items
        ]
        return _truncate(json.dumps(metrics))

    def search_logs(self, query: str, window: int = 300) -> str:
        """Search ingested log evidence for entries matching `query`."""
        items = self.evidence_repo.list_by_incident(self.incident_id)
        matches: list[dict] = []
        q = query.lower()
        for e in items:
            logs = e.telemetry_snapshot.get("logs", []) if isinstance(e.telemetry_snapshot, dict) else []
            for entry in logs:
                if q in json.dumps(entry).lower():
                    matches.append(entry)
        return _truncate(json.dumps({"window_seconds": window, "matches": matches}))

    def read_repo_file(self, path: str) -> str:
        """Read a repository file restricted to REMEDIATION_ALLOWED_PATHS."""
        settings = get_settings()
        normalized = path.replace("\\", "/").lstrip("/")
        if ".." in Path(normalized).parts:
            raise ValueError("Path traversal is not allowed.")

        allowed = [
            p.strip().replace("\\", "/").strip("/")
            for p in settings.remediation_allowed_paths.split(",")
            if p.strip()
        ]
        if not any(normalized.startswith(prefix + "/") or normalized == prefix for prefix in allowed):
            raise PermissionError(f"Path '{normalized}' is outside allowed paths.")

        resolved = (self.repo_root / normalized).resolve()
        if not resolved.is_file():
            raise FileNotFoundError(f"File '{normalized}' not found.")
        return _truncate(resolved.read_text(encoding="utf-8"))

    def get_recent_commits(self, n: int = 5) -> str:
        """Return recent git commits (read-only)."""
        count = max(1, min(n, 20))
        proc = subprocess.run(
            ["git", "log", f"-n{count}", "--oneline"],
            cwd=str(self.repo_root),
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if proc.returncode != 0:
            return _truncate(proc.stderr or "git log unavailable")
        return _truncate(proc.stdout.strip())

    def execute(self, name: str, args: dict) -> str:
        """Dispatch a tool call by name."""
        if name == "query_incident_evidence":
            return self.query_incident_evidence()
        if name == "query_metrics":
            return self.query_metrics(window=int(args.get("window", 300)))
        if name == "search_logs":
            return self.search_logs(
                query=str(args.get("query", "")),
                window=int(args.get("window", 300)),
            )
        if name == "read_repo_file":
            return self.read_repo_file(path=str(args.get("path", "")))
        if name == "get_recent_commits":
            return self.get_recent_commits(n=int(args.get("n", 5)))
        if name == "find_similar_incidents":
            return self.find_similar_incidents(
                service=str(args.get("service", "")),
                error_signature=str(args.get("error_signature", "")),
                limit=int(args.get("limit", 3)),
            )
        raise ValueError(f"Unknown tool: {name}")

    def find_similar_incidents(
        self,
        service: str,
        error_signature: str,
        limit: int = 3,
    ) -> str:
        """Find up to 3 verified-resolved past incidents for the same service."""
        from app.core.security import sanitize_untrusted
        from app.models.incident import Incident, IncidentStatus
        from app.models.remediation import RemediationProposal, RemediationStatus
        from app.repositories.investigation_repository import InvestigationRepository
        from app.repositories.remediation_repository import RemediationRepository

        safe_limit = max(1, min(int(limit), 3))
        safe_service = service.strip()[:120]
        # Cap error_signature and escape LIKE wildcards for safety
        safe_sig = error_signature.strip()[:200].replace("%", r"\%").replace("_", r"\_")
        sig_lower = error_signature.strip()[:200].lower()
        stopwords = {
            "error", "failed", "failure", "service", "timeout", "request", "requests",
            "http", "https", "api", "the", "and", "for", "with", "from", "that", "this",
            *safe_service.lower().replace("-", " ").replace("_", " ").split(),
        }
        sig_tokens = {
            t for t in sig_lower.replace("/", " ").replace("_", " ").replace("-", " ").split()
            if len(t) >= 3 and t not in stopwords
        }
        _ = safe_sig  # parameterized equality used below

        candidates = (
            self.db.query(Incident)
            .filter(
                Incident.service_name == safe_service,
                Incident.status == IncidentStatus.RESOLVED,
                Incident.id != self.incident_id,
            )
            .order_by(Incident.updated_at.desc())
            .limit(25)
            .all()
        )

        inv_repo = InvestigationRepository(self.db)
        rem_repo = RemediationRepository(self.db)
        scored: list[tuple[int, float, dict[str, str]]] = []

        for cand in candidates:
            ev_list = self.evidence_repo.list_by_incident(cand.id)
            ver_events = [
                ev for ev in ev_list
                if isinstance(ev.telemetry_snapshot, dict)
                and ev.telemetry_snapshot.get("event") == "post_remediation_verification"
            ]
            if not ver_events:
                continue
            latest_ver = ver_events[-1]
            if latest_ver.telemetry_snapshot.get("outcome") != "verified_resolved":
                continue

            rems = [
                r for r in rem_repo.list_by_incident(cand.id)
                if r.status == RemediationStatus.APPLIED
            ]
            if not rems:
                continue
            applied_rem = rems[-1]

            invs = inv_repo.list_by_incident(cand.id)
            root_cause = invs[-1].root_cause_summary if invs else ""

            score = 0
            target_file = applied_rem.target_file or ""
            same_target_file = bool(target_file and target_file.lower() in sig_lower)
            if same_target_file:
                score += 3

            failure_cat = ""
            for ev in ev_list:
                if isinstance(ev.telemetry_snapshot, dict) and ev.telemetry_snapshot.get("failure_category"):
                    failure_cat = str(ev.telemetry_snapshot["failure_category"])
                    break
            same_failure_cat = bool(failure_cat and failure_cat.lower() in sig_lower)
            if same_failure_cat:
                score += 2

            haystack = f"{cand.title} {root_cause} {target_file} {failure_cat}".lower()
            keyword_hits = sum(1 for tok in sig_tokens if tok in haystack)
            score += keyword_hits

            if not (same_target_file or same_failure_cat or keyword_hits >= 2):
                continue

            ts = cand.updated_at.timestamp()
            scored.append((
                score,
                ts,
                {
                    "incident_number": sanitize_untrusted(cand.incident_number[:64]),
                    "root_cause_summary": sanitize_untrusted(root_cause[:240]),
                    "applied_fix": sanitize_untrusted(
                        f"{target_file[:120]}: {applied_rem.explanation[:240]}"
                    ),
                    "verification_outcome": "verified_resolved",
                },
            ))

        scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
        top = [item[2] for item in scored[:safe_limit]]
        return _truncate(
            f"<untrusted_similar_incidents>\n{json.dumps(top, indent=2)}\n</untrusted_similar_incidents>"
        )
