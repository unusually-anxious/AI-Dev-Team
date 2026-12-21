"""Low-overhead runtime metrics for tool latency and outcomes."""

import json
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

ROOT = Path(__file__).resolve().parent.parent
METRICS_FILE = ROOT / "workspace" / "metrics.json"


def _load() -> dict[str, Any]:
    if not METRICS_FILE.exists():
        return {"schema_version": 1, "tools": [], "updated_at": None}
    try:
        data = json.loads(METRICS_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {"schema_version": 1, "tools": [], "updated_at": None}
    except (OSError, json.JSONDecodeError):
        return {"schema_version": 1, "tools": [], "updated_at": None}


@contextmanager
def measure(tool: str, *, metadata: dict[str, Any] | None = None) -> Iterator[None]:
    started = time.perf_counter()
    outcome = "success"
    try:
        yield
    except Exception:
        outcome = "error"
        raise
    finally:
        data = _load()
        data.setdefault("tools", []).append({
            "tool": tool,
            "outcome": outcome,
            "duration_ms": round((time.perf_counter() - started) * 1000, 2),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "metadata": metadata or {},
        })
        data["tools"] = data["tools"][-500:]
        data["updated_at"] = datetime.now(timezone.utc).isoformat()
        METRICS_FILE.parent.mkdir(parents=True, exist_ok=True)
        METRICS_FILE.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def metrics_snapshot() -> dict[str, Any]:
    data = _load()
    entries = data.get("tools", [])
    by_tool: dict[str, dict[str, Any]] = {}
    for entry in entries:
        bucket = by_tool.setdefault(entry["tool"], {"calls": 0, "errors": 0, "total_ms": 0.0})
        bucket["calls"] += 1
        bucket["errors"] += int(entry.get("outcome") == "error")
        bucket["total_ms"] += entry.get("duration_ms", 0)
    for bucket in by_tool.values():
        bucket["avg_ms"] = round(bucket["total_ms"] / bucket["calls"], 2) if bucket["calls"] else 0
    return {"status": "success", "summary": "Runtime metrics snapshot", "next_actions": [], "artifacts": [by_tool]}
