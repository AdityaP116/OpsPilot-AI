"""Isolated patch validation service running fixed tests in a temporary copy."""

import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundException
from app.models.remediation import RemediationProposal, RemediationStatus
from app.repositories.remediation_repository import RemediationRepository

_HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
_DANGEROUS_ADDED_RE = re.compile(r"\b(os\.environ|subprocess|socket|eval\s*\(|exec\s*\()")


def scan_diff_for_dangerous_code(diff_text: str) -> str | None:
    """Reject added diff lines containing dangerous primitives (os.environ, subprocess, socket, eval, exec)."""
    for line in diff_text.splitlines():
        if line.startswith("+") and not line.startswith("+++"):
            if m := _DANGEROUS_ADDED_RE.search(line[1:]):
                return f"Disallowed primitive '{m.group(1)}' in added diff line."
    return None


def apply_unified_diff(original_text: str, diff_text: str) -> str:
    """Apply a unified diff to original_text in memory; raise ValueError on mismatch."""
    orig_lines = original_text.splitlines(keepends=True)
    diff_lines = diff_text.splitlines(keepends=True)

    result: list[str] = []
    orig_idx = 0
    i = 0

    while i < len(diff_lines):
        line = diff_lines[i]
        m = _HUNK_RE.match(line)
        if not m:
            i += 1
            continue

        start_line = max(0, int(m.group(1)) - 1)
        if start_line < orig_idx:
            raise ValueError("Overlapping diff hunks.")
        result.extend(orig_lines[orig_idx:start_line])
        orig_idx = start_line
        i += 1

        while i < len(diff_lines) and not diff_lines[i].startswith("@@") and not diff_lines[i].startswith("--- "):
            hline = diff_lines[i]
            if hline.startswith(" "):
                expected = hline[1:]
                if orig_idx >= len(orig_lines) or orig_lines[orig_idx].rstrip("\r\n") != expected.rstrip("\r\n"):
                    raise ValueError(f"Context mismatch at line {orig_idx + 1}.")
                result.append(orig_lines[orig_idx])
                orig_idx += 1
            elif hline.startswith("-"):
                expected = hline[1:]
                if orig_idx >= len(orig_lines) or orig_lines[orig_idx].rstrip("\r\n") != expected.rstrip("\r\n"):
                    raise ValueError(f"Delete mismatch at line {orig_idx + 1}.")
                orig_idx += 1
            elif hline.startswith("+"):
                result.append(hline[1:])
            i += 1

    result.extend(orig_lines[orig_idx:])
    return "".join(result)


class PatchValidationService:
    """Validates a RemediationProposal in an isolated temporary copy."""

    def __init__(self, db: Session, repo_root: Path | None = None) -> None:
        self.db = db
        self.repo = RemediationRepository(db)
        self.repo_root = repo_root or Path(__file__).resolve().parents[3]

    def validate_proposal(self, proposal_id: uuid.UUID) -> RemediationProposal:
        """Copy service to temp dir, scan diff, apply diff, run fixed pytest, and store result."""
        proposal = self.repo.get_proposal(proposal_id)
        if proposal is None:
            raise NotFoundException(message=f"RemediationProposal '{proposal_id}' not found.")

        if danger := scan_diff_for_dangerous_code(proposal.patch_diff):
            proposal.status = RemediationStatus.FAILED
            proposal.validated_at = datetime.now(timezone.utc)
            proposal.validation_result = {"passed": False, "error": danger}
            return self.repo.update_proposal(proposal)

        src_service = self.repo_root / "services" / "payment_api"
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            tmp_service = tmp_root / "services" / "payment_api"
            shutil.copytree(src_service, tmp_service)

            target_path = tmp_root / proposal.target_file
            try:
                original = target_path.read_text(encoding="utf-8")
                patched = apply_unified_diff(original, proposal.patch_diff)
                target_path.write_text(patched, encoding="utf-8")
            except Exception as exc:
                proposal.status = RemediationStatus.FAILED
                proposal.validated_at = datetime.now(timezone.utc)
                proposal.validation_result = {
                    "passed": False,
                    "error": f"Patch failed to apply: {exc}",
                }
                return self.repo.update_proposal(proposal)

            minimal_env = {
                "PATH": os.environ.get("PATH", ""),
                "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
                "TEMP": os.environ.get("TEMP", ""),
                "TMP": os.environ.get("TMP", ""),
                "PYTHONDONTWRITEBYTECODE": "1",
            }
            proc = subprocess.run(
                [sys.executable, "-m", "pytest", "-q"],
                cwd=str(tmp_service),
                env=minimal_env,
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            output = (proc.stdout + "\n" + proc.stderr).strip()[:2000]
            passed = proc.returncode == 0
            diff_hash = hashlib.sha256(proposal.patch_diff.encode("utf-8")).hexdigest()
            proposal.status = RemediationStatus.VALIDATED if passed else RemediationStatus.FAILED
            proposal.validated_at = datetime.now(timezone.utc)
            proposal.validation_result = {
                "passed": passed,
                "returncode": proc.returncode,
                "diff_hash": diff_hash,
                "output": output,
            }
            return self.repo.update_proposal(proposal)
