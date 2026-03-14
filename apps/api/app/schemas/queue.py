from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field

from app.schemas.common import now_utc


class QueueStatus(str, Enum):
    pending = "pending"
    leased = "leased"
    completed = "completed"
    failed = "failed"
    cancelled = "cancelled"


class QueueItem(BaseModel):
    queue_id: str
    task_id: str
    parent_task_id: str | None = None
    tenant_id: str
    status: QueueStatus
    priority: str = "medium"
    scheduled_at: datetime = Field(default_factory=now_utc)
    locked_by: str | None = None
    locked_until: datetime | None = None
    attempts: int = 0
    max_attempts: int = 0
    last_error: str | None = None
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)


class EnqueueResult(BaseModel):
    root_task_id: str
    queued_task_ids: list[str] = Field(default_factory=list)
    skipped_task_ids: list[str] = Field(default_factory=list)
    pending_count: int = 0
    payload: dict[str, Any] = Field(default_factory=dict)


class DispatchResult(BaseModel):
    leased: int
    completed: int
    failed: int
    rescheduled: int
    cancelled: int
