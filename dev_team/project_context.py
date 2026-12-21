"""Bounded, file-backed project context shared by agents between sessions."""

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .audit import record_event

ROOT = Path(__file__).resolve().parent.parent
CONTEXT_FILE = ROOT / "workspace" / "project_context.json"
MAX_ENTRIES = 100

DEFAULT_CONTEXT = {
    "schema_version": 1,
    "requirements": [],
    "architecture_decisions": [],
    "known_issues": [],
    "history": [],
    "test_results": [],
}


def _write(data: dict[str, Any]) -> None:
    CONTEXT_FILE.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix="context-", suffix=".tmp", dir=CONTEXT_FILE.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
            handle.write("\n")
        os.replace(name, CONTEXT_FILE)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def read_context() -> dict[str, Any]:
    if not CONTEXT_FILE.exists():
        return json.loads(json.dumps(DEFAULT_CONTEXT))
    try:
        data = json.loads(CONTEXT_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return json.loads(json.dumps(DEFAULT_CONTEXT))
    if not isinstance(data, dict):
        return json.loads(json.dumps(DEFAULT_CONTEXT))
    for key, value in DEFAULT_CONTEXT.items():
        data.setdefault(key, value if key == "schema_version" else [])
    return data


def add_context(kind: str, content: str, *, source: str = "agent") -> dict[str, Any]:
    allowed = {"requirements", "architecture_decisions", "known_issues", "history"}
    if kind not in allowed:
        return {"error": f"Unsupported context kind: {kind}"}
    if not isinstance(content, str) or not content.strip():
        return {"error": "Context content must be non-empty text"}
    context = read_context()
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "source": source[:64],
        "content": content.strip()[:4000],
    }
    context[kind] = [*context[kind], entry][-MAX_ENTRIES:]
    _write(context)
    record_event("context_added", kind=kind, source=source)
    return {"status": "recorded", "kind": kind}


def record_test_result(result: dict[str, Any], *, task_id: str | None = None) -> dict[str, Any]:
    context = read_context()
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "task_id": task_id,
        "status": result.get("status", "unknown"),
        "exit_code": result.get("exit_code"),
        "output": str(result.get("output", result.get("message", "")))[-6000:],
    }
    context["test_results"] = [*context["test_results"], entry][-MAX_ENTRIES:]
    _write(context)
    record_event("test_result_recorded", task_id=task_id, status=entry["status"])
    return {"status": "recorded"}
