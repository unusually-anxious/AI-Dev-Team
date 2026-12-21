
import subprocess
import sys
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

def run_quality_gate() -> dict:
    """Run project tests and Git checks, returning verified results."""
    try:
        result = subprocess.run(
            [sys.executable, str(ROOT / "quality_gate.py")],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=120,
            check=False
        )

        report_file = ROOT / "workspace" / "quality_report.json"
        report = {}

        if report_file.exists():
            report = json.loads(
                report_file.read_text(encoding="utf-8")
            )

        return {
            "passed": result.returncode == 0,
            "exit_code": result.returncode,
            "output": (result.stdout + result.stderr)[-4000:],
            "report": report
        }
    except Exception as e:
        return {"passed": False, "error": str(e)}
