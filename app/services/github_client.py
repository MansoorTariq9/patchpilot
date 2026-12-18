import base64
import re
import time
from typing import Any, Dict, List, Optional, Tuple

import httpx

GITHUB_API = "https://api.github.com"

_IGNORED_PARTS = {
    "node_modules", ".git", ".venv", "venv", "__pycache__", "dist", "build",
    ".next", ".pytest_cache", "coverage", ".idea", ".vscode",
}
_CODE_EXTS = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".go", ".rs", ".java", ".kt", ".rb",
    ".php", ".c", ".cpp", ".h", ".cs", ".swift", ".sql", ".html", ".css",
    ".json", ".yml", ".yaml", ".toml", ".md", ".sh",
}


def parse_repo_url(raw: str) -> Tuple[str, str]:
    """Parse 'owner/repo' or full GitHub URL into (owner, repo)."""
    s = raw.strip().rstrip("/")
    if s.endswith(".git"):
        s = s[:-4]
    match = re.search(r"(?:github\.com/)?([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)$", s)
    if not match:
        raise ValueError("Invalid GitHub repository format. Use 'owner/repo' or a full GitHub URL.")
    return match.group(1), match.group(2)


def _headers(token: Optional[str] = None) -> Dict[str, str]:
    h = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "PatchPilot-Agent/1.0",
    }
    clean = (token or "").strip()
    if clean:
        h["Authorization"] = f"Bearer {clean}"
    return h


def _is_relevant_path(path: str) -> bool:
    parts = path.split("/")
    if any(p in _IGNORED_PARTS for p in parts):
        return False
    if "." not in parts[-1]:
        return False
    ext = "." + parts[-1].rsplit(".", 1)[-1].lower()
    if parts[-1].endswith((".min.js", ".min.css", ".lock", ".map")):
        return False
    return ext in _CODE_EXTS


async def inspect_repository(owner: str, repo: str, token: Optional[str] = None) -> Dict[str, Any]:
    """Fetch repo metadata, default branch, filtered file tree, and open issues."""
    async with httpx.AsyncClient(timeout=15.0) as client:
        repo_resp = await client.get(f"{GITHUB_API}/repos/{owner}/{repo}", headers=_headers(token))
        if repo_resp.status_code == 404:
            raise ValueError(f"Repository '{owner}/{repo}' not found (or private without a valid token).")
        if repo_resp.status_code >= 400:
            raise ValueError(f"GitHub API error ({repo_resp.status_code}): {repo_resp.text[:200]}")
        meta = repo_resp.json()
        default_branch = meta.get("default_branch", "main")

        tree_resp = await client.get(
            f"{GITHUB_API}/repos/{owner}/{repo}/git/trees/{default_branch}?recursive=1",
            headers=_headers(token),
        )
        files: List[str] = []
        if tree_resp.status_code == 200:
            raw_tree = tree_resp.json().get("tree", [])
            files = [
                item["path"]
                for item in raw_tree
                if item.get("type") == "blob" and _is_relevant_path(item.get("path", ""))
            ][:180]

        issues_resp = await client.get(
            f"{GITHUB_API}/repos/{owner}/{repo}/issues?state=open&per_page=15",
            headers=_headers(token),
        )
        issues: List[Dict[str, Any]] = []
        if issues_resp.status_code == 200:
            for item in issues_resp.json():
                if "pull_request" in item:
                    continue
                issues.append(
                    {
                        "number": item["number"],
                        "title": item["title"],
                        "body": (item.get("body") or "")[:1200],
                        "url": item.get("html_url", ""),
                        "labels": [l.get("name", "") for l in item.get("labels", [])],
                    }
                )

    return {
        "owner": owner,
        "repo": repo,
        "full_name": f"{owner}/{repo}",
        "description": meta.get("description") or "",
        "default_branch": default_branch,
        "private": bool(meta.get("private", False)),
        "stars": meta.get("stargazers_count", 0),
        "file_count": len(files),
        "files": files,
        "issues": issues,
        "can_open_pr": bool((token or "").strip()),
    }


async def fetch_file_content(
    owner: str,
    repo: str,
    path: str,
    ref: str,
    token: Optional[str] = None,
) -> Dict[str, Any]:
    """Fetch a single text file and its blob SHA from GitHub."""
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(
            f"{GITHUB_API}/repos/{owner}/{repo}/contents/{path}",
            params={"ref": ref},
            headers=_headers(token),
        )
        if resp.status_code >= 400:
            raise ValueError(f"Could not fetch '{path}' ({resp.status_code}).")
        data = resp.json()
        raw_b64 = data.get("content", "")
        content = base64.b64decode(raw_b64).decode("utf-8", errors="replace")
        return {"path": path, "sha": data["sha"], "content": content}


async def open_pull_request(
    owner: str,
    repo: str,
    base_branch: str,
    file_path: str,
    patched_content: str,
    commit_message: str,
    pr_title: str,
    pr_body: str,
    token: str,
) -> Dict[str, Any]:
    """Create a branch, commit the patched file, and open a real GitHub Pull Request."""
    if not token.strip():
        raise ValueError("A GitHub Personal Access Token is required to create branches and open Pull Requests.")

    branch_name = f"patchpilot/fix-{int(time.time())}"
    headers = _headers(token)

    async with httpx.AsyncClient(timeout=20.0) as client:
        # 1. Get SHA of base branch tip
        ref_resp = await client.get(
            f"{GITHUB_API}/repos/{owner}/{repo}/git/ref/heads/{base_branch}",
            headers=headers,
        )
        if ref_resp.status_code >= 400:
            raise ValueError(f"Could not read base branch '{base_branch}' ({ref_resp.status_code}).")
        base_sha = ref_resp.json()["object"]["sha"]

        # 2. Create new branch
        create_ref = await client.post(
            f"{GITHUB_API}/repos/{owner}/{repo}/git/refs",
            headers=headers,
            json={"ref": f"refs/heads/{branch_name}", "sha": base_sha},
        )
        if create_ref.status_code >= 400:
            raise ValueError(f"Could not create branch '{branch_name}' ({create_ref.status_code}): {create_ref.text[:200]}")

        # 3. Get file SHA on the new branch
        file_resp = await client.get(
            f"{GITHUB_API}/repos/{owner}/{repo}/contents/{file_path}",
            params={"ref": branch_name},
            headers=headers,
        )
        if file_resp.status_code >= 400:
            raise ValueError(f"Could not read '{file_path}' on branch '{branch_name}'.")
        file_sha = file_resp.json()["sha"]

        # 4. Commit patched file
        b64_content = base64.b64encode(patched_content.encode("utf-8")).decode("ascii")
        update_resp = await client.put(
            f"{GITHUB_API}/repos/{owner}/{repo}/contents/{file_path}",
            headers=headers,
            json={
                "message": commit_message,
                "content": b64_content,
                "sha": file_sha,
                "branch": branch_name,
            },
        )
        if update_resp.status_code >= 400:
            raise ValueError(f"Commit failed ({update_resp.status_code}): {update_resp.text[:200]}")

        # 5. Open Pull Request
        pr_resp = await client.post(
            f"{GITHUB_API}/repos/{owner}/{repo}/pulls",
            headers=headers,
            json={
                "title": pr_title,
                "body": pr_body,
                "head": branch_name,
                "base": base_branch,
            },
        )
        if pr_resp.status_code >= 400:
            raise ValueError(f"PR creation failed ({pr_resp.status_code}): {pr_resp.text[:200]}")
        pr = pr_resp.json()

    return {
        "ok": True,
        "pr_number": pr["number"],
        "pr_url": pr["html_url"],
        "branch": branch_name,
        "title": pr["title"],
    }
