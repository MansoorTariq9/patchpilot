import time
from collections import defaultdict
from typing import Dict, List

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, PlainTextResponse

from app.core.config import settings
from app.schemas.api import (
    GitHubCreatePRRequest,
    GitHubInspectRequest,
    GitHubSolveRequest,
    RunAgentRequest,
)
from app.services import agent, github_agent, github_client, scenarios

router = APIRouter()

_RATE_LIMIT = 25
_WINDOW_SEC = 3600
_ip_hits: Dict[str, List[float]] = defaultdict(list)


def _enforce_rate_limit(ip: str) -> None:
    now = time.time()
    recent = [t for t in _ip_hits[ip] if now - t < _WINDOW_SEC]
    if len(recent) >= _RATE_LIMIT:
        raise HTTPException(status_code=429, detail="Demo rate limit reached. Please retry later.")
    recent.append(now)
    _ip_hits[ip] = recent


@router.get("/")
async def index():
    return FileResponse(settings.static_dir / "index.html")


@router.get("/health")
async def health():
    return {
        "status": "ok",
        "model": settings.patch_model,
        "api_configured": bool(settings.openai_api_key),
        "github_mode": True,
    }


@router.get("/api/scenarios")
async def list_scenarios():
    return {"scenarios": scenarios.get_scenarios()}


@router.get("/api/github-action")
async def get_github_action_yaml():
    path = settings.base_dir / "github-action" / "patchpilot.yml"
    return PlainTextResponse(path.read_text(encoding="utf-8"))


@router.post("/api/agent/run")
async def run_agent(req: RunAgentRequest, request: Request):
    if not settings.openai_api_key:
        raise HTTPException(status_code=503, detail="OPENAI_API_KEY is not configured.")
    _enforce_rate_limit(request.client.host if request.client else "unknown")
    return agent.run_autonomous_patch_agent(
        title=req.title,
        filename=req.filename,
        original_code=req.code,
        tests=req.tests,
        issue_description=req.issue_description,
    )


@router.post("/api/github/inspect")
async def github_inspect(req: GitHubInspectRequest):
    try:
        owner, repo = github_client.parse_repo_url(req.repo_url)
        return await github_client.inspect_repository(owner, repo, req.token)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/api/github/solve")
async def github_solve(req: GitHubSolveRequest, request: Request):
    if not settings.openai_api_key:
        raise HTTPException(status_code=503, detail="OPENAI_API_KEY is not configured.")
    _enforce_rate_limit(request.client.host if request.client else "unknown")
    try:
        return await github_agent.solve_github_issue(
            repo_url=req.repo_url,
            issue_title=req.issue_title,
            issue_body=req.issue_body,
            target_file_override=req.target_file or None,
            token=req.token,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/api/github/create-pr")
async def github_create_pr(req: GitHubCreatePRRequest):
    try:
        return await github_client.open_pull_request(
            owner=req.owner,
            repo=req.repo,
            base_branch=req.base_branch,
            file_path=req.file_path,
            patched_content=req.patched_code,
            commit_message=req.pr_title,
            pr_title=req.pr_title,
            pr_body=req.pr_body,
            token=req.token,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
