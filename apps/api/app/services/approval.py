from datetime import UTC, datetime

from fastapi import HTTPException

from app.core.audit import AuditLogger
from app.repositories.base import ApprovalStore
from app.schemas.approvals import (
    ApprovalActionRecord,
    ApprovalDecisionRequest,
    ApprovalRecord,
    ApprovalStatus,
    CreateApprovalRequest,
)
from app.schemas.common import new_id
from app.services.task_lifecycle import TaskLifecycleService


class ApprovalService:
    def __init__(self, approval_store: ApprovalStore, lifecycle: TaskLifecycleService, audit_logger: AuditLogger | None = None) -> None:
        self.approval_store = approval_store
        self.lifecycle = lifecycle
        self.audit_logger = audit_logger

    def create_approval(self, request: CreateApprovalRequest) -> ApprovalRecord:
        if not request.reason or not request.reason.strip():
            raise HTTPException(status_code=422, detail="审批原因为必填审计字段")
        if not request.requested_by or not request.requested_by.strip():
            raise HTTPException(status_code=422, detail="requested_by 为必填审计字段")
        self.lifecycle.mark_waiting_approval(request.task_id, request.reason, request.requested_by)
        record = ApprovalRecord(
            approval_id=new_id("apr"),
            task_id=request.task_id,
            tenant_id=request.tenant_id,
            status=ApprovalStatus.pending,
            reason=request.reason,
            requested_by=request.requested_by,
        )
        self.approval_store.save(record)
        self.approval_store.add_action(
            ApprovalActionRecord(
                action_id=new_id("apa"),
                approval_id=record.approval_id,
                action_type="requested",
                actor=request.requested_by,
                comment_text=request.reason,
            )
        )
        if self.audit_logger:
            self.audit_logger.log_event(
                "approval_action",
                {
                    "approval_id": record.approval_id,
                    "task_id": record.task_id,
                    "tenant_id": record.tenant_id,
                    "action_type": "requested",
                    "actor": request.requested_by,
                },
            )
        return record

    def get_approval(self, approval_id: str) -> ApprovalRecord:
        record = self.approval_store.get(approval_id)
        if not record:
            raise HTTPException(status_code=404, detail="审批单不存在")
        return record

    def list_actions(self, approval_id: str) -> list[ApprovalActionRecord]:
        self.get_approval(approval_id)
        return self.approval_store.list_actions(approval_id)

    def decide(self, approval_id: str, request: ApprovalDecisionRequest) -> ApprovalRecord:
        record = self.get_approval(approval_id)
        if record.status != ApprovalStatus.pending:
            raise HTTPException(status_code=400, detail="审批单已处理")
        if not request.decided_by or not request.decided_by.strip():
            raise HTTPException(status_code=422, detail="decided_by 为必填审计字段")
        if not request.comment or not request.comment.strip():
            raise HTTPException(status_code=422, detail="审批意见为必填审计字段")
        record.status = ApprovalStatus.approved if request.approved else ApprovalStatus.rejected
        record.decided_by = request.decided_by
        record.decision_comment = request.comment
        record.updated_at = datetime.now(UTC)
        self.approval_store.save(record)
        self.approval_store.add_action(
            ApprovalActionRecord(
                action_id=new_id("apa"),
                approval_id=record.approval_id,
                action_type=record.status.value,
                actor=request.decided_by,
                comment_text=request.comment,
            )
        )
        if self.audit_logger:
            self.audit_logger.log_event(
                "approval_action",
                {
                    "approval_id": record.approval_id,
                    "task_id": record.task_id,
                    "tenant_id": record.tenant_id,
                    "action_type": record.status.value,
                    "actor": request.decided_by,
                },
            )
        self.lifecycle.apply_approval_result(record)
        return record
