"""Deterministic validation at the boundary between agents and local side effects."""

import re
from pathlib import Path
from typing import Any

SAFE_AGENT_ID = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_-]*$")
WINDOWS_RESERVED = re.compile(r"(?i)^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(\..*)?$")
HARD_MAX_AGENT_ID_LENGTH = 64


def require_agent_id(value: Any, *, max_length: int = HARD_MAX_AGENT_ID_LENGTH) -> str:
    if isinstance(max_length, bool) or not isinstance(max_length, int) or not 1 <= max_length <= HARD_MAX_AGENT_ID_LENGTH:
        raise ValueError("agent ID length limit must be between 1 and 64")
    if not isinstance(value, str) or len(value) > max_length or not SAFE_AGENT_ID.fullmatch(value):
        raise ValueError("invalid agent identifier")
    return value


def workspace_path(workspace: Path, requested: str) -> Path:
    """Resolve a workspace-relative path and reject traversal/Win32 hazards."""
    if not isinstance(requested, str) or not requested.strip():
        raise ValueError("path is required")
    relative = Path(requested.replace("\\", "/"))
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("path must be workspace-relative")
    for part in relative.parts:
        if ":" in part or part.endswith((".", " ")) or WINDOWS_RESERVED.fullmatch(part):
            raise ValueError("path component is not portable")
    root = workspace.resolve(strict=True)
    candidate = (root / relative).resolve(strict=False)
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise ValueError("path escapes workspace") from exc
    return candidate


def bounded_text(value: Any, *, limit: int = 6000) -> str:
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100_000:
        raise ValueError("output limit must be between 1 and 100000")
    text = str(value)
    if len(text) <= limit:
        return text
    return text[-limit:] + f"\n[truncated; original length={len(text)}]"
