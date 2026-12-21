"""Read-only GitHub adapter using the authenticated gh CLI when available."""

import json
import re
import shutil
import subprocess
from typing import Any

from .security import bounded_text

REPO_NAME = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


def _repo_arg(repo: str | None) -> list[str]:
    if repo is None:
        return []
    if not isinstance(repo, str) or not REPO_NAME.fullmatch(repo):
        raise ValueError("repo must use owner/name format")
    return ["--repo", repo]


def _run_gh(args: list[str], *, json_output: bool = True) -> dict[str, Any]:
    if shutil.which("gh") is None:
        return {
            "status": "error",
            "summary": "GitHub CLI (gh) is not installed or not on PATH",
            "next_actions": ["Install gh and run gh auth login"],
            "artifacts": [],
        }
    try:
        result = subprocess.run(
            ["gh", *args], capture_output=True, text=True, timeout=30, check=False
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"status": "error", "summary": f"gh command failed: {exc}", "next_actions": [], "artifacts": []}
    output = bounded_text(result.stdout or result.stderr)
    if result.returncode != 0:
        return {"status": "error", "summary": "GitHub CLI returned an error", "next_actions": [output], "artifacts": []}
    if not json_output:
        return {"status": "success", "summary": "GitHub query completed", "next_actions": [], "artifacts": [output]}
    try:
        data = json.loads(output)
    except json.JSONDecodeError:
        return {"status": "error", "summary": "GitHub CLI returned invalid JSON", "next_actions": [], "artifacts": []}
    return {"status": "success", "summary": "GitHub query completed", "next_actions": [], "artifacts": [data]}


def github_repo_info(repo: str | None = None) -> dict[str, Any]:
    try:
        args = ["repo", "view", *_repo_arg(repo), "--json", "nameWithOwner,defaultBranchRef,isPrivate,url"]
    except ValueError as exc:
        return {"status": "error", "summary": str(exc), "next_actions": [], "artifacts": []}
    return _run_gh(args)


def github_list_pull_requests(repo: str | None = None, state: str = "open", limit: int = 20) -> dict[str, Any]:
    if state not in {"open", "closed", "merged", "all"} or not isinstance(limit, int) or not 1 <= limit <= 100:
        return {"status": "error", "summary": "Invalid state or limit", "next_actions": [], "artifacts": []}
    try:
        args = ["pr", "list", *_repo_arg(repo), "--state", state, "--limit", str(limit), "--json", "number,title,state,author,updatedAt,url"]
    except ValueError as exc:
        return {"status": "error", "summary": str(exc), "next_actions": [], "artifacts": []}
    return _run_gh(args)


def github_ci_status(repo: str | None = None, limit: int = 10) -> dict[str, Any]:
    if not isinstance(limit, int) or not 1 <= limit <= 100:
        return {"status": "error", "summary": "limit must be between 1 and 100", "next_actions": [], "artifacts": []}
    try:
        args = ["run", "list", *_repo_arg(repo), "--limit", str(limit), "--json", "databaseId,workflowName,status,conclusion,createdAt,url"]
    except ValueError as exc:
        return {"status": "error", "summary": str(exc), "next_actions": [], "artifacts": []}
    return _run_gh(args)


def github_view_pull_request(number: int, repo: str | None = None) -> dict[str, Any]:
    if isinstance(number, bool) or not isinstance(number, int) or number < 1:
        return {"status": "error", "summary": "PR number must be a positive integer", "next_actions": [], "artifacts": []}
    try:
        args = ["pr", "view", str(number), *_repo_arg(repo), "--json", "number,title,state,author,body,files,commits,statusCheckRollup,url"]
    except ValueError as exc:
        return {"status": "error", "summary": str(exc), "next_actions": [], "artifacts": []}
    return _run_gh(args)
