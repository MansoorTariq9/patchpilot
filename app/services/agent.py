import json
import time
from typing import Any, Dict, List

from openai import OpenAI

from app.core.config import settings
from app.prompts.agent import DIAGNOSE_AND_PATCH_PROMPT
from app.services import sandbox


def _log(steps: List[Dict[str, Any]], phase: str, status: str, message: str, detail: str = "") -> None:
    steps.append(
        {
            "phase": phase,
            "status": status,
            "message": message,
            "detail": detail,
            "timestamp_ms": int(time.time() * 1000),
        }
    )


def run_autonomous_patch_agent(
    title: str,
    filename: str,
    original_code: str,
    tests: str,
    issue_description: str = "",
) -> Dict[str, Any]:
    """Run the full autonomous self-healing CI/CD loop: Reproduce -> Diagnose -> Patch -> Verify -> PR."""
    t0 = time.perf_counter()
    steps: List[Dict[str, Any]] = []

    # Step 1: Reproduce failing tests in isolated sandbox
    baseline = sandbox.run_pytest_sandbox(filename, original_code, tests)
    if baseline["passed"]:
        _log(steps, "reproduce", "pass", "Baseline tests already pass — no patch required.", baseline["output"])
        return {
            "ok": True,
            "status": "already_passing",
            "attempts": 0,
            "steps": steps,
            "baseline": baseline,
            "final_test": baseline,
            "diff": {"unified_diff": "", "additions": 0, "deletions": 0},
            "patched_code": original_code,
            "root_cause": "No failing tests detected in the baseline run.",
            "fix_strategy": "No code modification needed.",
            "confidence": 100,
            "risk_level": "low",
            "pr_title": "",
            "pr_body": "",
            "total_duration_ms": round((time.perf_counter() - t0) * 1000, 1),
        }

    _log(
        steps,
        "reproduce",
        "fail",
        f"Reproduced CI failure in isolated sandbox ({baseline['duration_ms']} ms).",
        baseline["output"],
    )

    client = OpenAI(api_key=settings.openai_api_key)
    last_output = baseline["output"]
    current_code = original_code
    best_payload: Dict[str, Any] = {}
    final_test = baseline
    attempts = 0

    for attempt in range(1, settings.max_retries + 1):
        attempts = attempt
        _log(
            steps,
            "diagnose",
            "running",
            f"Attempt {attempt}/{settings.max_retries}: Diagnosing root cause & generating minimal patch...",
        )

        user_prompt = (
            f"Issue: {title}\n"
            f"Context: {issue_description}\n"
            f"Source File: {filename}\n\n"
            f"```python\n{current_code}\n```\n\n"
            f"Failing Test Suite (test_suite.py):\n```python\n{tests}\n```\n\n"
            f"Pytest Failure Output:\n```\n{last_output}\n```"
        )

        resp = client.chat.completions.create(
            model=settings.patch_model,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": DIAGNOSE_AND_PATCH_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.1,
        )
        payload = json.loads(resp.choices[0].message.content or "{}")
        best_payload = payload
        candidate_code = str(payload.get("patched_code") or current_code).strip()

        _log(
            steps,
            "patch",
            "done",
            f"Generated candidate fix (confidence {payload.get('confidence', 0)}%, risk: {payload.get('risk_level', 'low')}).",
            payload.get("root_cause", ""),
        )

        # Verify patch inside real pytest sandbox
        test_res = sandbox.run_pytest_sandbox(filename, candidate_code, tests)
        final_test = test_res

        if test_res["passed"]:
            _log(
                steps,
                "verify",
                "pass",
                f"All pytest checks PASSED on attempt {attempt} ({test_res['duration_ms']} ms).",
                test_res["output"],
            )
            current_code = candidate_code
            break

        _log(
            steps,
            "verify",
            "retry",
            f"Attempt {attempt} still failed — feeding traceback back for self-healing retry...",
            test_res["output"],
        )
        last_output = test_res["output"]
        current_code = candidate_code

    diff_info = sandbox.compute_diff(filename, original_code, current_code)
    fixed = final_test["passed"]
    _log(
        steps,
        "pr",
        "done" if fixed else "warn",
        "Pull Request diff ready for review." if fixed else "Max retries reached — draft diagnostic PR prepared.",
        f"+{diff_info['additions']} / -{diff_info['deletions']} lines changed in {filename}",
    )

    return {
        "ok": fixed,
        "status": "fixed" if fixed else "needs_review",
        "attempts": attempts,
        "steps": steps,
        "baseline": baseline,
        "final_test": final_test,
        "diff": diff_info,
        "patched_code": current_code,
        "root_cause": best_payload.get("root_cause", ""),
        "fix_strategy": best_payload.get("fix_strategy", ""),
        "confidence": int(best_payload.get("confidence", 85) if fixed else 35),
        "risk_level": best_payload.get("risk_level", "low"),
        "pr_title": best_payload.get("pr_title", f"fix: resolve {title.lower()}"),
        "pr_body": best_payload.get("pr_body", ""),
        "total_duration_ms": round((time.perf_counter() - t0) * 1000, 1),
    }
