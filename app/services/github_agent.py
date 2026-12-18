import json
import time
from typing import Any, Dict, List, Optional

from openai import OpenAI

from app.core.config import settings
from app.services import github_client, sandbox

FILE_SELECT_PROMPT = """You are PatchPilot, a Staff Software Engineer navigating a real GitHub repository.
Given a repository file tree and an issue description, choose the SINGLE most relevant file that should be edited to resolve the issue.

Return STRICT JSON:
{
  "target_file": "exact/path/from/tree.ext",
  "reasoning": "1 crisp sentence explaining why this file owns the issue."
}"""

GITHUB_PATCH_PROMPT = """You are PatchPilot, an autonomous Staff Software Engineer fixing a real GitHub issue.
Given the issue description and the full contents of the selected source file, produce a MINIMAL, clean, production-grade fix.

Return STRICT JSON:
{
  "root_cause": "Clear 1-2 sentence explanation of the root cause or needed change.",
  "fix_strategy": "1 crisp sentence describing the surgical edit.",
  "patched_code": "The COMPLETE updated file content (valid code, no markdown fences).",
  "confidence": integer 0-100,
  "risk_level": "low" | "medium" | "high",
  "pr_title": "Conventional commit PR title (e.g., fix: handle empty input gracefully)",
  "pr_body": "Markdown PR description with Summary, Changes, and Testing Notes."
}

Rules:
- Preserve existing style, imports, and unrelated code verbatim.
- Make only the minimal changes necessary to solve the issue cleanly."""


async def solve_github_issue(
    repo_url: str,
    issue_title: str,
    issue_body: str = "",
    target_file_override: Optional[str] = None,
    token: Optional[str] = None,
) -> Dict[str, Any]:
    """End-to-end real GitHub issue solver: Tree Scan -> File Select -> Fetch -> Patch -> Unified Diff."""
    t0 = time.perf_counter()
    steps: List[Dict[str, Any]] = []
    owner, repo = github_client.parse_repo_url(repo_url)

    # 1. Inspect repo tree
    info = await github_client.inspect_repository(owner, repo, token)
    files = info["files"]
    if not files:
        raise ValueError(f"No readable source files found in '{owner}/{repo}'.")

    steps.append(
        {
            "phase": "reproduce",
            "status": "done",
            "message": f"Connected to {owner}/{repo} (branch: {info['default_branch']}, {len(files)} source files indexed).",
            "detail": "",
        }
    )

    client = OpenAI(api_key=settings.openai_api_key)

    # 2. Select target file autonomously (unless user pinned one)
    if target_file_override and target_file_override in files:
        selected_file = target_file_override
        select_reason = "User-specified target file."
    else:
        tree_str = "\n".join(files[:180])
        sel_resp = client.chat.completions.create(
            model=settings.patch_model,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": FILE_SELECT_PROMPT},
                {
                    "role": "user",
                    "content": (
                        f"Repository: {owner}/{repo}\n"
                        f"Issue Title: {issue_title}\n"
                        f"Issue Body: {issue_body}\n\n"
                        f"File Tree:\n{tree_str}"
                    ),
                },
            ],
            temperature=0.0,
        )
        sel = json.loads(sel_resp.choices[0].message.content or "{}")
        selected_file = str(sel.get("target_file") or files[0]).strip()
        if selected_file not in files:
            selected_file = files[0]
        select_reason = sel.get("reasoning", "Selected as closest match to issue.")

    steps.append(
        {
            "phase": "diagnose",
            "status": "done",
            "message": f"Located target file: {selected_file}",
            "detail": select_reason,
        }
    )

    # 3. Fetch real file content from GitHub
    file_data = await github_client.fetch_file_content(
        owner, repo, selected_file, info["default_branch"], token
    )
    original_code = file_data["content"]

    if len(original_code) > 30000:
        raise ValueError(f"'{selected_file}' is too large ({len(original_code)} chars) for single-pass patching.")

    # 4. Generate minimal patch
    patch_resp = client.chat.completions.create(
        model=settings.patch_model,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": GITHUB_PATCH_PROMPT},
            {
                "role": "user",
                "content": (
                    f"Repository: {owner}/{repo}\n"
                    f"Issue Title: {issue_title}\n"
                    f"Issue Details:\n{issue_body}\n\n"
                    f"File Path: {selected_file}\n"
                    f"```\n{original_code}\n```"
                ),
            },
        ],
        temperature=0.1,
    )
    payload = json.loads(patch_resp.choices[0].message.content or "{}")
    patched_code = str(payload.get("patched_code") or original_code)
    diff_info = sandbox.compute_diff(selected_file, original_code, patched_code)

    steps.append(
        {
            "phase": "patch",
            "status": "done",
            "message": f"Generated minimal patch (+{diff_info['additions']} / -{diff_info['deletions']} lines in {selected_file}).",
            "detail": payload.get("root_cause", ""),
        }
    )

    steps.append(
        {
            "phase": "pr",
            "status": "done",
            "message": "Ready to open Pull Request on GitHub!" if token else "Diff ready! Add a GitHub token to open a real PR.",
            "detail": f"Target branch: {info['default_branch']}",
        }
    )

    return {
        "ok": True,
        "owner": owner,
        "repo": repo,
        "base_branch": info["default_branch"],
        "file_path": selected_file,
        "original_code": original_code,
        "patched_code": patched_code,
        "diff": diff_info,
        "root_cause": payload.get("root_cause", ""),
        "fix_strategy": payload.get("fix_strategy", ""),
        "confidence": int(payload.get("confidence", 85)),
        "risk_level": payload.get("risk_level", "low"),
        "pr_title": payload.get("pr_title", f"fix: {issue_title[:65]}"),
        "pr_body": payload.get("pr_body", ""),
        "steps": steps,
        "total_duration_ms": round((time.perf_counter() - t0) * 1000, 1),
    }
