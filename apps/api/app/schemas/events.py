from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.common import JsonDict, now_utc


class TaskEventRecord(BaseModel):
    event_id: str
    task_id: str
    event_type: str
    from_status: str | None = None
    to_status: str | None = None
    payload: JsonDict = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=now_utc)