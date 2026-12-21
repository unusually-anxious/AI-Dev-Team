from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys

from dev_team.sandbox_runner import run_sandboxed_pytest

ROOT = Path(__file__).resolve().parent
workspace = ROOT / "workspace"
report_file = workspace / "quality_report.json"


def run(command):
    result = subprocess.run(command, cwd=workspace, capture_output=True, text=True, timeout=90, check=False, shell=False)
    return {"passed": result.returncode == 0, "exit_code": result.returncode, "output": (result.stdout + result.stderr)[-5000:]}


print("=== AUTOMATED QUALITY GATE ===")
test_targets = ["workspace"]
if (ROOT / "tests").is_dir():
    test_targets.append("tests")
tests = run_sandboxed_pytest(ROOT, test_targets, sys.executable, timeout=90)

git_status = run(["git", "status", "--short"])
git_diff = run(["git", "diff", "--no-ext-diff", "--check"])
approved_for_review = tests["passed"] and git_status["passed"] and git_diff["passed"]

report = {
    "timestamp": datetime.now(timezone.utc).isoformat(),
    "tests": tests,
    "git_status": git_status,
    "git_diff_check": git_diff,
    "quality_gate": "PASSED" if approved_for_review else "BLOCKED",
    "approval_required": True,
}
report_file.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

print("Tests:", "PASS" if tests["passed"] else "FAIL")
print("Git:", "PASS" if git_status["passed"] else "FAIL")
print("Diff check:", "PASS" if git_diff["passed"] else "FAIL")
print("Quality gate:", report["quality_gate"])
print("Report:", report_file)

if not approved_for_review:
    sys.exit(1)
