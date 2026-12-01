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
        raise ValueError(f"Unknown tool: {name}")
