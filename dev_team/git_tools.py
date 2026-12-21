import subprocess
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parent.parent / "workspace"

def git_status() -> dict:
    """Check the Git status of the development workspace."""
    try:
        result = subprocess.run(
            ["git", "status", "--short", "--branch"],
            cwd=WORKSPACE,
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"success": False, "output": str(exc), "exit_code": None}
    return {
        "success": result.returncode == 0,
        "output": result.stdout or result.stderr,
        "exit_code": result.returncode,
    }
