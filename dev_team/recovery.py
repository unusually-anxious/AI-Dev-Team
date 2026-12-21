"""Bounded test-failure recovery coordinator; no hidden model retry loop."""

import re

from .audit import record_event
from .project_context import record_test_result
from .task_tools import get_task, update_task, update_task_metadata, create_task
from .testing_tools import run_python_tests
from .security import bounded_text


def classify_failure(output: str) -> str:
    text = output.lower()
    if "syntaxerror" in text or "indentationerror" in text:
        return "syntax"
    if "assertionerror" in text or "failed" in text:
        return "test_assertion"
    if "timeout" in text:
        return "timeout"
    if "importerror" in text or "modulenotfounderror" in text:
        return "dependency_or_import"
    return "unknown_test_failure"


def recover_failed_tests(task_id: str, max_attempts: int = 3) -> dict:
    if not isinstance(max_attempts, int) or isinstance(max_attempts, bool) or not 1 <= max_attempts <= 5:
        return {"error": "max_attempts must be between 1 and 5"}
    task = get_task(task_id)
    if not task:
        return {"error": "Unknown task"}
    attempts = int(task.get("recovery", {}).get("attempts", 0))
    if attempts >= max_attempts:
        update_task(task_id, "blocked", "recovery retry limit reached")
        return {"task_id": task_id, "status": "blocked", "escalated": True, "attempts": attempts}
    result = run_python_tests()
    record_test_result(result, task_id=task_id)
    recovery = {"attempts": attempts + 1, "last_status": result.get("status"), "last_failure": None}
    if result.get("status") == "passed":
        update_task_metadata(task_id, recovery=recovery)
        update_task(task_id, "review", "tests passed after recovery attempt")
        record_event("recovery_succeeded", task_id=task_id, attempts=attempts + 1)
        return {"task_id": task_id, "status": "review", "tests": result, "attempts": attempts + 1}
    output = str(result.get("output", result.get("message", "")))
    failure_type = classify_failure(output)
    recovery["last_failure"] = {"type": failure_type, "summary": bounded_text(output, limit=2000)}
    update_task_metadata(task_id, recovery=recovery)
    if attempts + 1 >= max_attempts:
        update_task(task_id, "blocked", "recovery retry limit reached")
        record_event("recovery_escalated", task_id=task_id, attempts=attempts + 1, failure_type=failure_type)
        return {"task_id": task_id, "status": "blocked", "escalated": True, "failure_type": failure_type, "tests": result}
    debug = create_task(
        f"Diagnose {failure_type} failure for {task_id} (attempt {attempts + 1})",
        "debugging_specialist",
        f"Inspect the bounded test output, identify the root cause, and propose a fix.\n\n{output[-2000:]}",
    )
    update_task(task_id, "blocked", f"tests failed; debugging task created ({failure_type})")
    record_event("recovery_dispatched", task_id=task_id, failure_type=failure_type, debugging_task=debug.get("task_id"))
    return {"task_id": task_id, "status": "blocked", "failure_type": failure_type, "debugging_task": debug, "tests": result}
