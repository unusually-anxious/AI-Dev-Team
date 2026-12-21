
import ast
from pathlib import Path

WORKSPACE = (Path(__file__).resolve().parent.parent / "workspace").resolve()

def project_explorer() -> dict:
    """List project files in the development workspace."""
    files = [
        str(p.relative_to(WORKSPACE))
        for p in WORKSPACE.rglob("*")
        if p.is_file()
        and not any(x in {".git", "__pycache__", ".pytest_cache", ".venv"}
                    for x in p.relative_to(WORKSPACE).parts)
    ]
    return {"files": sorted(files)[:200]}

def code_search(keyword: str) -> dict:
    """Search Python source files for a keyword."""
    if not keyword or len(keyword) > 100:
        return {"error": "Invalid keyword"}

    matches = []

    for p in WORKSPACE.rglob("*.py"):
        if any(x in {".git", "__pycache__", ".venv"} for x in p.parts):
            continue

        for number, line in enumerate(
            p.read_text(encoding="utf-8", errors="replace").splitlines(),
            start=1
        ):
            if keyword.lower() in line.lower():
                matches.append({
                    "file": str(p.relative_to(WORKSPACE)),
                    "line": number,
                    "text": line[:200]
                })

            if len(matches) >= 100:
                return {"matches": matches}

    return {"matches": matches}

def python_syntax_check() -> dict:
    """Check Python source syntax without executing project code."""
    errors = []
    checked = 0

    for p in WORKSPACE.rglob("*.py"):
        if any(x in {".git", "__pycache__", ".venv"} for x in p.parts):
            continue

        checked += 1

        try:
            ast.parse(p.read_text(encoding="utf-8-sig"))
        except (SyntaxError, UnicodeError) as e:
            errors.append({
                "file": str(p.relative_to(WORKSPACE)),
                "error": str(e)
            })

    return {
        "passed": len(errors) == 0,
        "files_checked": checked,
        "errors": errors
    }
