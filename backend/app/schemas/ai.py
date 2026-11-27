from typing import Any

from pydantic import BaseModel, Field


class GenerateResumeRequest(BaseModel):
    target_position: str
    language: str = "zh-CN"
    personal_info: str = ""
    basics: dict[str, Any] = Field(default_factory=dict)
    education: str = ""
    skills: list[str] = Field(default_factory=list)
    projects: str = ""
    work: str = ""
    awards: str = ""
    expected_location: str = ""
    expected_salary: str = ""
    status: str = ""
    style: str = "技术型"
