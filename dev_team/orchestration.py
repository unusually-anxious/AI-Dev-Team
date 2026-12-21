"""Bounded, redacted activity state for autonomous director-to-agent runs."""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .security import bounded_text

ROOT = Path(__file__).resolve().parent.parent
ORCHESTRATION_FILE = ROOT / "workspace" / "orchestration.json"
MAX_EVENTS = 100
MAX_SESSIONS = 50


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _blank() -> dict[str, Any]:
    return {"schema_version": 1, "sessions": {}}


def _read() -> dict[str, Any]:
    if not ORCHESTRATION_FILE.is_file():
        return _blank()
    try:
        value = json.loads(ORCHESTRATION_FILE.read_text(encoding="utf-8"))
        if not isinstance(value, dict):
            return _blank()
        value.setdefault("schema_version", 1)
        value.setdefault("sessions", {})
        return value
    except (OSError, json.JSONDecodeError):
        return _blank()


def _write(data: dict[str, Any]) -> None:
    ORCHESTRATION_FILE.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix="orchestration-", suffix=".tmp", dir=ORCHESTRATION_FILE.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
            handle.write("\n")
        os.replace(name, ORCHESTRATION_FILE)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def _session(data: dict[str, Any], session_id: str) -> dict[str, Any]:
    sessions = data.setdefault("sessions", {})
    current = sessions.get(session_id)
    if not isinstance(current, dict):
        current = {"status": "idle", "active_agent": "development_director", "events": []}
        sessions[session_id] = current
    current.setdefault("events", [])
    return current


def record_activity(
    session_id: str,
    event_type: str,
    agent: str,
    summary: str,
    *,
    status: str = "info",
    tool: str | None = None,
) -> dict[str, Any]:
    """Persist only high-level operational facts; never prompt or model reasoning."""
    if not isinstance(session_id, str) or not session_id:
        return {}
    data = _read()
    current = _session(data, session_id)
    event = {
        "at": _now(),
        "type": bounded_text(event_type, limit=40),
        "agent": bounded_text(agent, limit=80),
        "summary": bounded_text(summary, limit=240),
        "status": bounded_text(status, limit=24),
    }
    if tool:
        event["tool"] = bounded_text(tool, limit=100)
    current["events"] = [*current.get("events", []), event][-MAX_EVENTS:]
    current["updated_at"] = event["at"]
    current["active_agent"] = event["agent"]
    if status in {"running", "complete", "error", "stopped"}:
        current["status"] = status
    sessions = data["sessions"]
    if len(sessions) > MAX_SESSIONS:
        ordered = sorted(sessions.items(), key=lambda item: item[1].get("updated_at", ""))
        data["sessions"] = dict(ordered[-MAX_SESSIONS:])
    _write(data)
    return event


def begin_run(session_id: str) -> None:
    record_activity(session_id, "run_started", "development_director", "Director is coordinating the request.", status="running")


def finish_run(session_id: str, *, success: bool = True, stopped: bool = False) -> None:
    if stopped:
        record_activity(session_id, "run_stopped", "development_director", "Run stopped by the operator.", status="stopped")
    elif success:
        record_activity(session_id, "run_complete", "development_director", "Director returned a coordinated response.", status="complete")
    else:
        record_activity(session_id, "run_error", "development_director", "Run ended with an error; inspect the status and retry safely.", status="error")


def session_activity(session_id: str) -> dict[str, Any]:
    data = _read()
    current = data.get("sessions", {}).get(session_id, {})
    if not isinstance(current, dict):
        current = {}
    return {
        "status": current.get("status", "idle"),
        "active_agent": current.get("active_agent", "development_director"),
        "events": current.get("events", [])[-MAX_EVENTS:],
        "updated_at": current.get("updated_at"),
    }


def activity_snapshot() -> dict[str, Any]:
    data = _read()
    sessions = data.get("sessions", {})
    active = []
    recent: list[dict[str, Any]] = []
    for session_id, current in sessions.items():
        if not isinstance(current, dict):
            continue
        if current.get("status") == "running":
            active.append({"session_id": session_id, "active_agent": current.get("active_agent")})
        recent.extend({**event, "session_id": session_id} for event in current.get("events", []) if isinstance(event, dict))
    recent.sort(key=lambda event: event.get("at", ""), reverse=True)
    return {"active_runs": active, "recent_events": recent[:20]}
