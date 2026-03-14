from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field

from app.schemas.common import JsonDict, now_utc


class TaskStatus(str, Enum):
    pending = "pending"
    accepted = "accepted"
    running = "running"
    waiting_approval = "waiting_approval"
    approved = "approved"
    rejected = "rejected"
    completed = "completed"
    failed = "failed"
    cancelled = "cancelled"


class TaskPriority(str, Enum):
    low = "low"
    medium = "medium"
    high = "high"


class TaskKind(str, Enum):
    root = "root"
    child = "child"


class TaskPlanStep(BaseModel):
    title: str
    assigned_agent: str
    depends_on_step: int | None = None


class CreateTaskRequest(BaseModel):
    tenant_id: str
    title: str
    goal: str
    input_payload: JsonDict = Field(default_factory=dict)
    priority: TaskPriority = TaskPriority.medium
    approval_required: bool = False


class TaskRecord(BaseModel):
    task_id: str
    parent_task_id: str | None = None
    tenant_id: str
    title: str
    goal: str
    assigned_agent: str
    task_kind: TaskKind
    status: TaskStatus
    priority: TaskPriority
    approval_required: bool = False
    plan_step: int = 1
    depends_on_task_ids: list[str] = Field(default_factory=list)
    input_payload: JsonDict = Field(default_factory=dict)
    artifacts: list[JsonDict] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)


class StatusTransitionRequest(BaseModel):
    to_status: TaskStatus
    actor: str = "system"
    comment: str | None = None
    artifacts: list[JsonDict] = Field(default_factory=list)


class OrchestrateResult(BaseModel):
    root_task: TaskRecord
    child_tasks: list[TaskRecord] = Field(default_factory=list)
    plan: list[TaskPlanStep] = Field(default_factory=list)