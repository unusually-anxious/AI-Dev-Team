"""Windows process sandbox for project test execution."""

import ctypes
import ctypes.wintypes as wintypes
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Sequence

from .security import bounded_text

MAX_TIMEOUT_SECONDS = 300
MAX_OUTPUT_CHARS = 12_000
MAX_PROCESS_MEMORY = 512 * 1024 * 1024
MAX_ACTIVE_PROCESSES = 32


def _safe_targets(targets: Sequence[str]) -> list[str]:
    safe = []
    for target in targets:
        if not isinstance(target, str) or not target:
            raise ValueError("test targets must be relative paths")
        parts = Path(target.replace("\\", "/"))
        if parts.is_absolute() or ".." in parts.parts:
            raise ValueError("test targets must be relative paths")
        safe.append(target)
    return safe


def _ignore_copy(_directory: str, names: list[str]) -> set[str]:
    ignored = {".git", ".venv", "node_modules", ".playwright-browsers", ".npm-cache", ".agents", ".claude", ".codex", "data", ".env", "__pycache__", ".pytest_cache"}
    return {name for name in names if name in ignored}


class _JobObject:
    def __init__(self) -> None:
        self.handle = None

    def __enter__(self):
        if os.name != "nt":
            return self
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._kernel32 = kernel32
        kernel32.CreateJobObjectW.restype = wintypes.HANDLE
        self.handle = kernel32.CreateJobObjectW(None, None)
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())

        class Basic(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_longlong), ("PerJobUserTimeLimit", ctypes.c_longlong), ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t), ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD), ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD), ("SchedulingClass", wintypes.DWORD)]

        class IoCounters(ctypes.Structure):
            _fields_ = [(name, ctypes.c_ulonglong) for name in ("ReadOperationCount", "WriteOperationCount", "OtherOperationCount", "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]

        class Extended(ctypes.Structure):
            _fields_ = [("BasicLimitInformation", Basic), ("IoInfo", IoCounters), ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]

        info = Extended()
        info.BasicLimitInformation.LimitFlags = 0x00000100 | 0x00000008 | 0x00002000
        info.BasicLimitInformation.ActiveProcessLimit = MAX_ACTIVE_PROCESSES
        info.ProcessMemoryLimit = MAX_PROCESS_MEMORY
        kernel32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        if not kernel32.SetInformationJobObject(self.handle, 9, ctypes.byref(info), ctypes.sizeof(info)):
            raise ctypes.WinError(ctypes.get_last_error())
        return self

    def assign(self, process: subprocess.Popen) -> None:
        if os.name == "nt":
            self._kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
            if not self._kernel32.AssignProcessToJobObject(self.handle, wintypes.HANDLE(process._handle)):
                raise ctypes.WinError(ctypes.get_last_error())

    def terminate(self) -> None:
        if self.handle and os.name == "nt":
            self._kernel32.TerminateJobObject(self.handle, 1)

    def __exit__(self, *_args) -> None:
        if self.handle and os.name == "nt":
            self._kernel32.CloseHandle(self.handle)
            self.handle = None


def run_sandboxed_pytest(project_root: Path, targets: Sequence[str], python_executable: str, *, timeout: int = 90) -> dict:
    if not project_root.is_dir():
        return {"passed": False, "status": "error", "message": "Project root missing", "sandbox": "not_started"}
    if not isinstance(timeout, int) or isinstance(timeout, bool) or not 1 <= timeout <= MAX_TIMEOUT_SECONDS:
        return {"passed": False, "status": "error", "message": "timeout must be between 1 and 300 seconds", "sandbox": "not_started"}
    try:
        safe_targets = _safe_targets(targets)
    except ValueError as exc:
        return {"passed": False, "status": "error", "message": str(exc), "sandbox": "not_started"}

    output_file = None
    try:
        with tempfile.TemporaryDirectory(prefix="ai-dev-sandbox-") as temp_name:
            isolated = Path(temp_name) / "project"
            shutil.copytree(project_root, isolated, ignore=_ignore_copy)
            output_file = tempfile.TemporaryFile(mode="w+b")
            env = {key: os.environ[key] for key in ("SystemRoot", "WINDIR", "PATH", "PATHEXT", "COMSPEC", "TEMP", "TMP", "SYSTEMDRIVE") if key in os.environ}
            env.update({"PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUNBUFFERED": "1"})
            command = [python_executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *safe_targets]
            process = subprocess.Popen(command, cwd=isolated, env=env, stdin=subprocess.DEVNULL, stdout=output_file, stderr=subprocess.STDOUT, shell=False, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0)
            with _JobObject() as job:
                job.assign(process)
                timed_out = False
                try:
                    exit_code = process.wait(timeout=timeout)
                except subprocess.TimeoutExpired:
                    timed_out = True
                    job.terminate()
                    process.kill()
                    exit_code = process.wait(timeout=10)
            output_file.seek(0, os.SEEK_END)
            size = output_file.tell()
            output_file.seek(max(0, size - MAX_OUTPUT_CHARS), os.SEEK_SET)
            output = bounded_text(output_file.read().decode("utf-8", errors="replace"))
            sandbox = "windows_job_object" if os.name == "nt" else "disposable_workspace_copy"
            if timed_out:
                return {"passed": False, "status": "error", "exit_code": exit_code, "output": output, "message": f"Tests exceeded {timeout} seconds", "sandbox": sandbox}
            return {"passed": exit_code == 0, "status": "passed" if exit_code == 0 else "failed", "exit_code": exit_code, "output": output, "sandbox": sandbox}
    except (OSError, subprocess.SubprocessError) as exc:
        return {"passed": False, "status": "error", "message": f"Sandbox launch failed: {type(exc).__name__}", "output": bounded_text(exc), "sandbox": "not_started"}
    finally:
        if output_file is not None:
            output_file.close()
