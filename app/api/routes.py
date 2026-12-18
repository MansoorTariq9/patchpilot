import time
from collections import defaultdict
from typing import Dict, List

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, PlainTextResponse

from app.core.config import settings
from app.schemas.api import RunAgentRequest
from app.services import agent, scenarios

router = APIRouter()

_RATE_LIMIT = 20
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
