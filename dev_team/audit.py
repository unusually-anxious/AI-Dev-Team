"""Small, append-only audit log for orchestration decisions and side effects."""

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
AUDIT_LOG = ROOT / "workspace" / "audit_log.jsonl"
SECRET_PATTERN = re.compile(r"(?i)(api[_-]?key|token|secret|password)(\s*[:=]\s*)([^\s,;]+)")


def _redact(value: Any) -> Any:
    if isinstance(value, str):
        return SECRET_PATTERN.sub(r"\1\2[REDACTED]", value)
    if isinstance(value, dict):
        redacted = {}
        for key, item in value.items():
            name = str(key).lower()
            redacted[str(key)] = "[REDACTED]" if any(token in name for token in ("key", "token", "secret", "password")) else _redact(item)
        return redacted
    if isinstance(value, list):
        return [_redact(item) for item in value]
    return value


def record_event(event: str, **details: Any) -> None:
    """Append a redacted event. Logging must never block the workflow."""
    try:
        AUDIT_LOG.parent.mkdir(parents=True, exist_ok=True)
        record = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event": event,
            "details": _redact(details),
        }
        with AUDIT_LOG.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, sort_keys=True) + "\n")
    except OSError:
        # A diagnostic log must not turn a safe state transition into a crash.
        return
