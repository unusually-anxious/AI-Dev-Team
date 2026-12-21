from pathlib import Path
import subprocess

WORKSPACE = Path(__file__).resolve().parent.parent / "workspace"

def git_diff() -> dict:
    """Show uncommitted Git changes without modifying files."""
    try:
        result = subprocess.run(
            ["git", "diff", "--no-ext-diff"],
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
        "output": (result.stdout or result.stderr)[-12000:],
        "exit_code": result.returncode,
    }
