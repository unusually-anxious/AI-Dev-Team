"""Local dashboard server for the AI development team command center."""

from __future__ import annotations

import argparse
import json
import subprocess
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from dev_team import task_tools, workflow
from dev_team.agent import refresh_model
from dev_team.chat_service import available_agents, list_sessions, send_message, session_view
from dev_team.orchestration import activity_snapshot
from dev_team.model_config import configure_runtime, model_status
from dev_team.security import bounded_text

ROOT = Path(__file__).resolve().parent
HTML_FILE = ROOT / "dashboard.html"
WORKSPACE = ROOT / "workspace"
MAX_BODY_BYTES = 16_384
OPERATOR_HEADER = "X-Local-Operator"
OPERATOR_TOKEN = "AI-DEV-LOCAL"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _git_snapshot() -> dict[str, Any]:
    try:
        result = subprocess.run(
            ["git", "-C", str(WORKSPACE), "status", "--short"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            check=False,
        )
        lines = [line for line in result.stdout.splitlines() if line.strip()]
        if result.returncode != 0:
            return {"available": False, "changed": 0, "error": bounded_text(result.stderr or "Git status unavailable")}
        return {"available": True, "changed": len(lines), "lines": lines[:12], "error": ""}
    except (OSError, subprocess.SubprocessError) as exc:
        return {"available": False, "changed": 0, "error": f"Git status unavailable: {type(exc).__name__}"}


def _agent_snapshot() -> list[dict[str, Any]]:
    try:
        from dev_team.agent import root_agent
        from dev_team.orchestration import activity_snapshot

        active_agents = {item.get("active_agent") for item in activity_snapshot().get("active_runs", [])}
        agents = [{"name": root_agent.name, "tools": len(root_agent.tools), "role": "director", "availability": "working" if root_agent.name in active_agents else "available", "active": root_agent.name in active_agents}]
        agents.extend({"name": agent.name, "tools": len(agent.tools), "role": "specialist", "availability": "working" if agent.name in active_agents else "available", "active": agent.name in active_agents} for agent in root_agent.sub_agents)
        return agents
    except Exception as exc:  # Dashboard availability must not depend on optional model packages.
        return [{"name": "Agent inventory unavailable", "tools": 0, "role": "degraded", "error": type(exc).__name__}]


def _quality_snapshot() -> dict[str, Any]:
    report_file = WORKSPACE / "quality_report.json"
    if not report_file.is_file():
        return {"status": "not_run", "tests": None, "approval_required": False}
    try:
        report = json.loads(report_file.read_text(encoding="utf-8"))
        return {
            "status": report.get("quality_gate", "unknown"),
            "tests": report.get("tests", {}).get("passed"),
            "approval_required": bool(report.get("approval_required")),
            "timestamp": report.get("timestamp"),
        }
    except (OSError, json.JSONDecodeError):
        return {"status": "unreadable", "tests": None, "approval_required": False}


def _task_view(task_id: str, task: dict[str, Any]) -> dict[str, Any]:
    history = task.get("history", []) if isinstance(task.get("history"), list) else []
    workflow_data = task.get("workflow", {}) if isinstance(task.get("workflow"), dict) else {}
    return {
        "id": task_id,
        "title": str(task.get("title", "Untitled task"))[:200],
        "description": str(task.get("description", ""))[:400],
        "status": str(task.get("status", "unknown")),
        "agent": str(task.get("assigned_to", task.get("agent", "Unassigned"))),
        "created_at": task.get("created_at"),
        "updated_at": task.get("updated_at"),
        "workflow": {
            "stage": workflow_data.get("stage", "unstarted"),
            "assigned_agent": workflow_data.get("assigned_agent"),
            "stage_index": workflow_data.get("stage_index"),
        },
        "history": history[-6:],
    }


def build_state() -> dict[str, Any]:
    raw_tasks = task_tools.list_tasks()
    tasks = [_task_view(task_id, task) for task_id, task in raw_tasks.items() if isinstance(task, dict)]
    tasks.sort(key=lambda task: (task["status"], task["id"]))
    approval = [task for task in tasks if task["status"] == "awaiting_approval"]
    active = [task for task in tasks if task["status"] in {"assigned", "in_progress", "testing", "review", "security_review", "quality_gate"}]
    blocked = [task for task in tasks if task["status"] == "blocked"]
    completed = [task for task in tasks if task["status"] == "completed"]
    return {
        "generated_at": _utc_now(),
        "system": "ready" if not blocked else "attention",
        "tasks": tasks,
        "metrics": {
            "total": len(tasks),
            "active": len(active),
            "approval": len(approval),
            "blocked": len(blocked),
            "completed": len(completed),
        },
        "agents": _agent_snapshot(),
        "git": _git_snapshot(),
        "quality": _quality_snapshot(),
        "pipeline": [stage for stage, _, _ in workflow.STAGES],
        "chat_agents": available_agents(),
        "orchestration": activity_snapshot(),
        "model": model_status(),
        "controls": {"local_only": True, "operator_confirmation": True},
    }


def apply_action(task_id: str, action: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    payload = payload or {}
    notes = str(payload.get("notes", ""))[:1000]
    if action == "start":
        return workflow.start_workflow(task_id)
    if action == "advance":
        outcome = payload.get("outcome", "passed")
        return workflow.advance_workflow(task_id, outcome=outcome, notes=notes)
    if action == "block":
        return workflow.advance_workflow(task_id, outcome="failed", notes=notes or "Operator blocked from dashboard")
    if action == "reopen":
        return task_tools.update_task(task_id, "in_progress", notes or "Operator reopened from dashboard")
    if action == "approve":
        return workflow.approve_workflow(task_id, True, notes)
    if action == "send_back":
        return workflow.approve_workflow(task_id, False, notes)
    return {"error": "Unsupported dashboard action"}


class DashboardHandler(BaseHTTPRequestHandler):
    server_version = "AIDevDashboard/1.0"

    def log_message(self, _format: str, *_args: Any) -> None:
        return

    def _send(self, status: int, content_type: str, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, value: dict[str, Any]) -> None:
        self._send(status, "application/json; charset=utf-8", json.dumps(value).encode("utf-8"))

    def do_GET(self) -> None:  # noqa: N802 - stdlib handler API
        path = urlparse(self.path).path
        if path == "/favicon.ico":
            self._send(204, "image/x-icon", b"")
            return
        if path in {"/", "/dashboard.html"}:
            try:
                self._send(200, "text/html; charset=utf-8", HTML_FILE.read_bytes())
            except OSError:
                self._json(500, {"error": "Dashboard asset is unavailable"})
            return
        if path == "/api/state":
            self._json(200, build_state())
            return
        if path == "/api/chat":
            query = urlparse(self.path).query
            from urllib.parse import parse_qs
            session_id = parse_qs(query).get("session_id", ["chat-dashboard"])[0]
            try:
                self._json(200, session_view(session_id))
            except ValueError as exc:
                self._json(400, {"error": str(exc)})
            return
        if path == "/api/sessions":
            self._json(200, {"sessions": list_sessions()})
            return
        self._json(404, {"error": "Not found"})

    def do_POST(self) -> None:  # noqa: N802 - stdlib handler API
        if self.headers.get(OPERATOR_HEADER) != OPERATOR_TOKEN:
            self._json(403, {"error": "Local operator confirmation required"})
            return
        path = urlparse(self.path).path.strip("/").split("/")
        if path == ["api", "model"]:
            content_length = int(self.headers.get("Content-Length", "0"))
            if content_length > MAX_BODY_BYTES:
                self._json(413, {"error": "Request body is too large"})
                return
            try:
                body = self.rfile.read(content_length) if content_length else b"{}"
                payload = json.loads(body.decode("utf-8"))
                if not isinstance(payload, dict):
                    raise ValueError("Request payload must be an object")
                result = configure_runtime(
                    payload.get("model"),
                    payload.get("api_key"),
                    clear_api_key=bool(payload.get("clear_api_key", False)),
                )
                refresh_model()
                self._json(200, result)
            except ValueError as exc:
                self._json(400, {"error": str(exc)})
            except Exception:
                self._json(500, {"error": "Model configuration could not be applied"})
            return
        if path == ["api", "chat"]:
            content_length = int(self.headers.get("Content-Length", "0"))
            if content_length > MAX_BODY_BYTES:
                self._json(413, {"error": "Request body is too large"})
                return
            try:
                body = self.rfile.read(content_length) if content_length else b"{}"
                payload = json.loads(body.decode("utf-8"))
                if not isinstance(payload, dict):
                    raise ValueError("Request payload must be an object")
                result = send_message(payload.get("session_id", ""), payload.get("message", ""), payload.get("agent"))
                self._json(200, result)
            except ValueError as exc:
                self._json(400, {"error": str(exc)})
            except Exception:
                self._json(502, {"error": "Agent chat is unavailable; verify the model runtime and try again"})
            return
        if len(path) != 4 or path[:2] != ["api", "tasks"] or path[3] == "":
            self._json(404, {"error": "Not found"})
            return
        content_length = int(self.headers.get("Content-Length", "0"))
        if content_length > MAX_BODY_BYTES:
            self._json(413, {"error": "Request body is too large"})
            return
        try:
            body = self.rfile.read(content_length) if content_length else b"{}"
            payload = json.loads(body.decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("Request payload must be an object")
            result = apply_action(path[2], path[3], payload)
        except (ValueError, json.JSONDecodeError) as exc:
            self._json(400, {"error": str(exc)})
            return
        status = 400 if "error" in result else 200
        self._json(status, result)


def main() -> None:
    parser = argparse.ArgumentParser(description="Serve the local AI development team dashboard")
    parser.add_argument("--host", default="127.0.0.1", choices=("127.0.0.1", "localhost"))
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    server = ThreadingHTTPServer((args.host, args.port), DashboardHandler)
    print(f"AI Dev Team dashboard: http://{args.host}:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
