"""Deterministic development pipeline state for the Development Director."""

from .audit import record_event
from .task_tools import get_task, list_tasks, update_task

STAGES = [
    ("planning", "project_manager", "in_progress"),
    ("architecture", "software_architect", "in_progress"),
    ("implementation", "python_developer", "in_progress"),
    ("testing", "automated_testing_engineer", "testing"),
    ("review", "code_reviewer", "review"),
    ("security_review", "security_engineer", "security_review"),
    ("quality_gate", "development_director", "quality_gate"),
    ("human_approval", "human", "awaiting_approval"),
]


def _save_workflow(task_id: str, workflow: dict) -> None:
    tasks = list_tasks()
    tasks[task_id]["workflow"] = workflow
    # Reuse the task module's transition writer through a no-op update when possible.
    from .task_tools import _write  # local import keeps the public API small
    _write(tasks)


def start_workflow(task_id: str) -> dict:
    task = get_task(task_id)
    if not task:
        return {"error": "Unknown task"}
    if task.get("dependencies"):
        tasks = list_tasks()
        incomplete = [dep for dep in task["dependencies"] if tasks.get(dep, {}).get("status") != "completed"]
        if incomplete:
            return {"error": "Dependencies incomplete", "dependencies": incomplete}
    result = update_task(task_id, "in_progress", "workflow started")
    if "error" in result:
        return result
    workflow = {"stage_index": 0, "stage": STAGES[0][0], "assigned_agent": STAGES[0][1], "started_at": task.get("created_at"), "history": []}
    _save_workflow(task_id, workflow)
    record_event("workflow_started", task_id=task_id, stage=STAGES[0][0])
    return {"task_id": task_id, "stage": STAGES[0][0], "assigned_agent": STAGES[0][1], "status": "in_progress"}


def advance_workflow(task_id: str, outcome: str = "passed", notes: str = "") -> dict:
    task = get_task(task_id)
    workflow = task.get("workflow") if task else None
    if not task or not isinstance(workflow, dict):
        return {"error": "Workflow has not been started"}
    if outcome not in {"passed", "failed"}:
        return {"error": "Outcome must be passed or failed"}
    index = int(workflow.get("stage_index", 0))
    current = STAGES[index]
    if outcome == "failed":
        update_task(task_id, "blocked", f"workflow stage failed: {current[0]}; {notes}")
        workflow["last_failure"] = {"stage": current[0], "notes": notes[:1000]}
        _save_workflow(task_id, workflow)
        return {"task_id": task_id, "status": "blocked", "failed_stage": current[0]}
    if index == len(STAGES) - 1:
        return {"error": "Human approval is the final stage; use explicit approval to complete"}
    next_index = index + 1
    workflow["history"].append({"stage": current[0], "outcome": outcome, "notes": notes[:1000]})
    workflow["stage_index"] = next_index
    workflow["stage"] = STAGES[next_index][0]
    workflow["assigned_agent"] = STAGES[next_index][1]
    next_status = STAGES[next_index][2]
    status_result = update_task(task_id, next_status, f"workflow advanced to {workflow['stage']}")
    if "error" in status_result:
        return status_result
    _save_workflow(task_id, workflow)
    record_event("workflow_advanced", task_id=task_id, stage=workflow["stage"])
    return {"task_id": task_id, "stage": workflow["stage"], "assigned_agent": workflow["assigned_agent"], "status": next_status}


def approve_workflow(task_id: str, approved: bool, notes: str = "") -> dict:
    task = get_task(task_id)
    if not task or task.get("status") != "awaiting_approval":
        return {"error": "Task is not awaiting approval"}
    if not approved:
        return update_task(task_id, "in_progress", f"human approval declined; {notes}")
    return update_task(task_id, "completed", f"human approval granted; {notes}")
