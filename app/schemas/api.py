from typing import Optional

from pydantic import BaseModel, Field


class RunAgentRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=160)
    filename: str = Field(default="module.py", min_length=3, max_length=80)
    code: str = Field(..., min_length=10, max_length=25000)
    tests: str = Field(..., min_length=10, max_length=25000)
    issue_description: str = Field(default="", max_length=2000)


class GitHubInspectRequest(BaseModel):
    repo_url: str = Field(..., min_length=3, max_length=240)
    token: Optional[str] = None


class GitHubSolveRequest(BaseModel):
    repo_url: str = Field(..., min_length=3, max_length=240)
    issue_title: str = Field(..., min_length=3, max_length=200)
    issue_body: str = Field(default="", max_length=4000)
    target_file: Optional[str] = None
    token: Optional[str] = None


class GitHubCreatePRRequest(BaseModel):
    owner: str
    repo: str
    base_branch: str
    file_path: str
    patched_code: str
    pr_title: str
    pr_body: str
    token: str = Field(..., min_length=10)
