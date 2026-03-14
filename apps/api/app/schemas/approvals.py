from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field

from app.schemas.common import now_utc


class ApprovalStatus(str, Enum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"


class CreateApprovalRequest(BaseModel):
    task_id: str
    tenant_id: str
    reason: str
    requested_by: str


class ApprovalDecisionRequest(BaseModel):
    decided_by: str
    approved: bool
    comment: str | None = None


class ApprovalRecord(BaseModel):
    approval_id: str
    task_id: str
    tenant_id: str
    status: ApprovalStatus
    reason: str
    requested_by: str
    decided_by: str | None = None
    decision_comment: str | None = None
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)


class ApprovalActionRecord(BaseModel):
    action_id: str
    approval_id: str
    action_type: str
    actor: str
    comment_text: str | None = None
    created_at: datetime = Field(default_factory=now_utc)
