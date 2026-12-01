"""Thin GitHub REST API adapter for opening remediation Pull Requests."""

from dataclasses import dataclass

import httpx

from app.core.config import get_settings
from app.core.exceptions import AppException


@dataclass
class PullRequestResult:
    """Result returned after opening a GitHub Pull Request."""

    pr_url: str
    pr_number: int
    branch_name: str


class GitHubAdapter:
    """Thin mockable adapter over GitHub REST API v3.

    TODO: Verify live GitHub REST API calls against a real repository with GITHUB_TOKEN.
    """

    def __init__(self, timeout_seconds: float = 10.0) -> None:
        self.timeout_seconds = timeout_seconds

    def create_remediation_pr(
        self,
        *,
        branch_name: str,
        title: str,
        body: str,
        target_file: str,
        patch_diff: str,
    ) -> PullRequestResult:
        """Create a branch and open a Pull Request on GitHub."""
        settings = get_settings()
        if not settings.github_token or not settings.github_repo:
            raise AppException(
                message="GITHUB_TOKEN and GITHUB_REPO must be configured to ship PRs.",
                status_code=503,
            )

        headers = {
            "Authorization": f"Bearer {settings.github_token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        base_url = f"https://api.github.com/repos/{settings.github_repo}"

        with httpx.Client(timeout=self.timeout_seconds, headers=headers) as client:
            ref_resp = client.get(f"{base_url}/git/ref/heads/{settings.github_base_branch}")
            ref_resp.raise_for_status()
            base_sha = ref_resp.json()["object"]["sha"]

            create_ref = client.post(
                f"{base_url}/git/refs",
                json={"ref": f"refs/heads/{branch_name}", "sha": base_sha},
            )
            create_ref.raise_for_status()

            pr_resp = client.post(
                f"{base_url}/pulls",
                json={
                    "title": title,
                    "body": f"{body}\n\nTarget file: `{target_file}`\n```diff\n{patch_diff}\n```",
                    "head": branch_name,
                    "base": settings.github_base_branch,
                },
            )
            pr_resp.raise_for_status()
            pr_data = pr_resp.json()

        return PullRequestResult(
            pr_url=pr_data["html_url"],
            pr_number=int(pr_data["number"]),
            branch_name=branch_name,
        )
