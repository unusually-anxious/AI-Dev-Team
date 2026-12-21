"""Persistent task management with explicit, deterministic state transitions."""

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from .audit import record_event
from .security import require_agent_id

DB = Path(__file__).resolve().parent.parent / "workspace" / "tasks.json"
STATUSES = {
    "assigned", "in_progress", "testing", "review", "security_review",
    "quality_gate", "blocked", "awaiting_approval", "completed",
}
TRANSITIONS = {
    "assigned": {"in_progress", "blocked"},
    "in_progress": {"testing", "blocked"},
    "testing": {"in_progress", "review", "blocked"},
    "review": {"in_progress", "security_review", "blocked"},
    "security_review": {"in_progress", "quality_gate", "blocked"},
    "quality_gate": {"in_progress", "awaiting_approval", "blocked"},
    "blocked": {"assigned", "in_progress"},
    "awaiting_approval": {"in_progress", "completed", "blocked"},
    "completed": set(),
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _write(tasks: dict) -> None:
    DB.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix="tasks-", suffix=".tmp", dir=DB.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(tasks, handle, indent=2)
            handle.write("\n")
        os.replace(name, DB)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def list_tasks() -> dict:
    if not DB.exists():
        return {}
    try:
        data = json.loads(DB.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def get_task(task_id: str) -> dict:
    task = list_tasks().get(task_id)
    return task if isinstance(task, dict) else {}


def update_task_metadata(task_id: str, **fields) -> dict:
    """Persist bounded orchestration metadata without changing task status."""
    tasks = list_tasks()
    task = tasks.get(task_id)
    if not isinstance(task, dict):
        return {"error": "Unknown task"}
    for key, value in fields.items():
        if key.startswith("_"):
            return {"error": "Invalid metadata key"}
        task[key] = value
    task["updated_at"] = _now()
    _write(tasks)
    return {"task_id": task_id, "status": task.get("status")}


def create_task(title: str, assigned_to: str, description: str, dependencies: list[str] | None = None) -> dict:
    if not isinstance(title, str) or not title.strip():
        return {"error": "Task title is required"}
    try:
        assigned_to = require_agent_id(assigned_to)
    except ValueError as exc:
        return {"error": str(exc)}
    if not isinstance(description, str):
        return {"error": "Task description must be text"}
    tasks = list_tasks()
    numbers = []
    for key in tasks:
        if key.startswith("TASK-") and key[5:].isdigit():
            numbers.append(int(key[5:]))
    task_id = f"TASK-{max(numbers, default=0) + 1:04d}"
    missing = [dep for dep in (dependencies or []) if dep not in tasks]
    if missing:
        return {"error": f"Unknown dependencies: {', '.join(missing)}"}
    tasks[task_id] = {
        "title": title.strip()[:200],
        "assigned_to": assigned_to.strip()[:64],
        "description": description[:8000],
        "status": "assigned",
        "dependencies": list(dependencies or []),
        "created_at": _now(),
        "updated_at": _now(),
        "history": [{"at": _now(), "from": None, "to": "assigned", "reason": "created"}],
    }
    _write(tasks)
    record_event("task_created", task_id=task_id, assigned_to=assigned_to)
    return {"task_id": task_id, "status": "assigned"}


def update_task(task_id: str, status: str, reason: str = "") -> dict:
    tasks = list_tasks()
    task = tasks.get(task_id)
    if not isinstance(task, dict):
        return {"error": "Unknown task"}
    if status not in STATUSES:
        return {"error": f"Invalid status: {status}"}
    current = task.get("status", "assigned")
    if status != current and status not in TRANSITIONS.get(current, set()):
        return {"error": f"Invalid transition: {current} -> {status}", "allowed": sorted(TRANSITIONS.get(current, set()))}
    if status == current:
        return {"task_id": task_id, "status": status, "changed": False}
    task["status"] = status
    task["updated_at"] = _now()
    task.setdefault("history", []).append({"at": _now(), "from": current, "to": status, "reason": reason[:500]})
    _write(tasks)
    record_event("task_status_changed", task_id=task_id, previous=current, status=status, reason=reason)
    return {"task_id": task_id, "status": status, "changed": True}
