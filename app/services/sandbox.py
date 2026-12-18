import difflib
import importlib.util
import sys
import tempfile
import time
import traceback
from pathlib import Path
from typing import Any, Dict


def run_pytest_sandbox(filename: str, code: str, tests: str) -> Dict[str, Any]:
    """Execute test_* functions in an isolated temp directory without subprocess import issues on serverless runtimes."""
    safe_name = Path(filename).name
    if not safe_name.endswith(".py"):
        safe_name = f"{safe_name}.py"
    module_name = safe_name[:-3]

    t0 = time.perf_counter()
    passed_count = 0
    failed_entries = []

    with tempfile.TemporaryDirectory(prefix="patchpilot_") as tmpdir:
        tmp = Path(tmpdir)
        src_path = tmp / safe_name
        test_path = tmp / "test_suite.py"
        src_path.write_text(code, encoding="utf-8")
        test_path.write_text(tests, encoding="utf-8")

        prev_module = sys.modules.pop(module_name, None)
        sys.path.insert(0, str(tmp))
        try:
            # Load source module
            src_spec = importlib.util.spec_from_file_location(module_name, src_path)
            if src_spec is None or src_spec.loader is None:
                raise ImportError(f"Could not load source module {safe_name}")
            src_mod = importlib.util.module_from_spec(src_spec)
            sys.modules[module_name] = src_mod
            src_spec.loader.exec_module(src_mod)

            # Load test suite module
            test_spec = importlib.util.spec_from_file_location("_pp_test_suite", test_path)
            if test_spec is None or test_spec.loader is None:
                raise ImportError("Could not load test_suite.py")
            test_mod = importlib.util.module_from_spec(test_spec)
            test_spec.loader.exec_module(test_mod)

            test_fns = [
                (name, fn)
                for name, fn in vars(test_mod).items()
                if name.startswith("test_") and callable(fn)
            ]
            if not test_fns:
                return {
                    "passed": False,
                    "output": "ERROR: No test_* functions found in test_suite.py.",
                    "duration_ms": round((time.perf_counter() - t0) * 1000, 1),
                }

            for name, fn in test_fns:
                try:
                    fn()
                    passed_count += 1
                except Exception:
                    tb = traceback.format_exc(limit=4).strip()
                    failed_entries.append(f"FAILED test_suite.py::{name}\n{tb}")
        except Exception:
            tb = traceback.format_exc(limit=5).strip()
            failed_entries.append(f"ERROR collecting tests\n{tb}")
        finally:
            if str(tmp) in sys.path:
                sys.path.remove(str(tmp))
            sys.modules.pop(module_name, None)
            if prev_module is not None:
                sys.modules[module_name] = prev_module

    if failed_entries:
        summary = f"{len(failed_entries)} failed, {passed_count} passed"
        output = "\n\n".join(failed_entries) + f"\n\n{summary}"
        passed = False
    else:
        output = f"{passed_count} passed"
        passed = True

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
