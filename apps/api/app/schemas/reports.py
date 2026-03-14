from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.schemas.common import JsonDict, now_utc


class ReportArtifact(BaseModel):
    report_type: str
    summary: str
    executive_summary: str
    sections: list[JsonDict] = Field(default_factory=list)
    recommended_actions: list[str] = Field(default_factory=list)


class ReportResponse(BaseModel):
    root_task_id: str
    generated_at: datetime = Field(default_factory=now_utc)
    report: ReportArtifact
    raw_payload: dict[str, Any] | None = None
