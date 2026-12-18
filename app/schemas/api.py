from pydantic import BaseModel, Field


class RunAgentRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=160)
    filename: str = Field(default="module.py", min_length=3, max_length=80)
    code: str = Field(..., min_length=10, max_length=25000)
    tests: str = Field(..., min_length=10, max_length=25000)
    issue_description: str = Field(default="", max_length=2000)
