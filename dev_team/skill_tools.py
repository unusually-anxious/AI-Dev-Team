"""Discover and load the project's existing SKILL.md catalog on demand."""

import re
from pathlib import Path
from typing import Any

from .security import bounded_text

SKILLS_ROOT = Path(__file__).resolve().parent.parent / "skills"
SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")


def _metadata(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8", errors="replace")
    name = path.parent.name
    description = ""
    match = re.search(r"^description:\s*(.+)$", text, re.MULTILINE)
    if match:
        description = match.group(1).strip().strip('"')
    return {"name": name, "description": description, "path": str(path)}


def list_skills() -> dict[str, Any]:
    if not SKILLS_ROOT.is_dir():
        return {"status": "error", "summary": "Skills directory is missing", "next_actions": [], "artifacts": []}
    skills = [_metadata(path) for path in sorted(SKILLS_ROOT.glob("*/SKILL.md"))]
    return {"status": "success", "summary": f"Discovered {len(skills)} skills", "next_actions": [], "artifacts": [skills]}


def load_skill(name: str) -> dict[str, Any]:
    if not isinstance(name, str) or not SAFE_NAME.fullmatch(name):
        return {"status": "error", "summary": "Invalid skill name", "next_actions": [], "artifacts": []}
    path = SKILLS_ROOT / name / "SKILL.md"
    if not path.is_file():
        return {"status": "error", "summary": f"Skill not found: {name}", "next_actions": ["Call list_skills to see available names"], "artifacts": []}
    return {"status": "success", "summary": f"Loaded skill: {name}", "next_actions": [], "artifacts": [{"name": name, "path": str(path), "content": bounded_text(path.read_text(encoding="utf-8", errors="replace"), limit=12_000)}]}
