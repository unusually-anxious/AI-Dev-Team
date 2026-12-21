import sys
from pathlib import Path

from .project_context import record_test_result
from .sandbox_runner import run_sandboxed_pytest
from .metrics import measure

WORKSPACE = Path(__file__).resolve().parent.parent / "workspace"


def run_python_tests() -> dict:
    """Run pytest in a disposable, resource-bounded workspace sandbox."""
    if not WORKSPACE.is_dir():
        result = {"status": "error", "message": "Workspace missing", "output": "Workspace missing", "sandbox": "not_started"}
        record_test_result(result)
        return result
    with measure("run_python_tests"):
        result = run_sandboxed_pytest(WORKSPACE, ["."], sys.executable, timeout=60)
    record_test_result(result)
    return result
