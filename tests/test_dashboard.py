from dashboard_server import apply_action, build_state


def test_dashboard_state_handles_empty_workspace(monkeypatch):
    monkeypatch.setattr("dashboard_server.task_tools.list_tasks", lambda: {})
    state = build_state()
    assert state["metrics"] == {"total": 0, "active": 0, "approval": 0, "blocked": 0, "completed": 0}
    assert state["tasks"] == []
    assert state["controls"]["local_only"] is True


def test_dashboard_state_normalizes_workflow_and_task_data(monkeypatch):
    monkeypatch.setattr(
        "dashboard_server.task_tools.list_tasks",
        lambda: {
            "TASK-0001": {
                "title": "Ship dashboard",
                "assigned_to": "python_developer",
                "status": "awaiting_approval",
                "workflow": {"stage": "human_approval", "assigned_agent": "human"},
                "history": [{"at": "2026-12-21T00:00:00Z", "from": "quality_gate", "to": "human_approval"}],
            }
        },
    )
    state = build_state()
    assert state["metrics"]["approval"] == 1
    assert state["tasks"][0]["workflow"]["stage"] == "human_approval"


def test_dashboard_action_dispatches_only_supported_operations(monkeypatch):
    monkeypatch.setattr("dashboard_server.workflow.start_workflow", lambda task_id: {"task_id": task_id, "status": "in_progress"})
    assert apply_action("TASK-0001", "start")["status"] == "in_progress"
    assert apply_action("TASK-0001", "delete")["error"] == "Unsupported dashboard action"
