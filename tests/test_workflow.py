import json

from dev_team import audit, project_context, task_tools
from dev_team import recovery, workflow


def configure_state(tmp_path, monkeypatch):
    db = tmp_path / "tasks.json"
    context = tmp_path / "project_context.json"
    log = tmp_path / "audit.jsonl"
    monkeypatch.setattr(task_tools, "DB", db)
    monkeypatch.setattr(project_context, "CONTEXT_FILE", context)
    monkeypatch.setattr(audit, "AUDIT_LOG", log)
    return db, context, log


def test_workflow_enforces_order_and_requires_approval(tmp_path, monkeypatch):
    configure_state(tmp_path, monkeypatch)
    created = task_tools.create_task("Build feature", "python_developer", "Implement it")
    task_id = created["task_id"]

    assert task_tools.update_task(task_id, "review")["error"].startswith("Invalid transition")
    assert workflow.start_workflow(task_id)["stage"] == "planning"
    assert workflow.advance_workflow(task_id)["stage"] == "architecture"
    assert workflow.advance_workflow(task_id)["stage"] == "implementation"
    assert workflow.advance_workflow(task_id)["stage"] == "testing"
    assert workflow.advance_workflow(task_id)["stage"] == "review"
    assert workflow.advance_workflow(task_id)["stage"] == "security_review"
    assert workflow.advance_workflow(task_id)["stage"] == "quality_gate"
    assert workflow.advance_workflow(task_id)["stage"] == "human_approval"
    assert task_tools.get_task(task_id)["status"] == "awaiting_approval"
    assert workflow.approve_workflow(task_id, True)["status"] == "completed"


def test_failure_recovery_is_bounded_and_dispatches_debugging_task(tmp_path, monkeypatch):
    configure_state(tmp_path, monkeypatch)
    task_id = task_tools.create_task("Broken feature", "python_developer", "Fix it")["task_id"]
    workflow.start_workflow(task_id)
    monkeypatch.setattr(recovery, "run_python_tests", lambda: {
        "status": "failed", "exit_code": 1, "output": "AssertionError: expected 2"
    })

    result = recovery.recover_failed_tests(task_id, max_attempts=2)
    assert result["status"] == "blocked"
    assert result["failure_type"] == "test_assertion"
    assert result["debugging_task"]["task_id"] == "TASK-0002"
    assert task_tools.get_task(task_id)["recovery"]["attempts"] == 1


def test_context_is_persistent_and_audit_is_redacted(tmp_path, monkeypatch):
    _, context_file, audit_file = configure_state(tmp_path, monkeypatch)
    assert project_context.add_context("requirements", "Keep approval human-controlled") ["status"] == "recorded"
    assert "approval" in project_context.read_context()["requirements"][0]["content"]
    audit.record_event("secret_test", api_key="do-not-log-this")
    audit_lines = audit_file.read_text(encoding="utf-8").splitlines()
    assert "do-not-log-this" not in "\n".join(audit_lines)
    assert any(json.loads(line)["event"] == "secret_test" for line in audit_lines)
