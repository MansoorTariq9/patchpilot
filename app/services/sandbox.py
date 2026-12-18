import difflib
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict

from app.core.config import settings


def run_pytest_sandbox(filename: str, code: str, tests: str) -> Dict[str, Any]:
    """Execute pytest inside an isolated temporary directory with strict timeout."""
    safe_name = Path(filename).name
    if not safe_name.endswith(".py"):
        safe_name = f"{safe_name}.py"

    t0 = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="patchpilot_") as tmpdir:
        tmp = Path(tmpdir)
        (tmp / safe_name).write_text(code, encoding="utf-8")
        (tmp / "test_suite.py").write_text(tests, encoding="utf-8")

        try:
            proc = subprocess.run(
                [sys.executable, "-m", "pytest", "-q", "--tb=short", "test_suite.py"],
                cwd=tmp,
                capture_output=True,
                text=True,
                timeout=settings.test_timeout_sec,
            )
            output = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
            passed = proc.returncode == 0
        except subprocess.TimeoutExpired:
            output = f"ERROR: Test execution timed out after {settings.test_timeout_sec}s."
            passed = False

    return {
        "passed": passed,
        "output": output[-4000:],
        "duration_ms": round((time.perf_counter() - t0) * 1000, 1),
    }


def compute_diff(filename: str, original: str, patched: str) -> Dict[str, Any]:
    """Generate a unified diff and count added/removed lines for blast-radius metrics."""
    orig_lines = original.splitlines(keepends=True)
    patch_lines = patched.splitlines(keepends=True)
    diff_lines = list(
        difflib.unified_diff(
            orig_lines,
            patch_lines,
            fromfile=f"a/{filename}",
            tofile=f"b/{filename}",
            n=3,
        )
    )
    additions = sum(1 for l in diff_lines if l.startswith("+") and not l.startswith("+++"))
    deletions = sum(1 for l in diff_lines if l.startswith("-") and not l.startswith("---"))
    return {
        "unified_diff": "".join(diff_lines),
        "additions": additions,
        "deletions": deletions,
    }
