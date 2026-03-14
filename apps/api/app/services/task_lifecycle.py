from datetime import UTC, datetime

from fastapi import HTTPException

from app.core.audit import AuditLogger
from app.repositories.base import ApprovalStore, EventStore, TaskStore
from app.schemas.approvals import ApprovalRecord, ApprovalStatus
from app.schemas.common import new_id
from app.schemas.events import TaskEventRecord
from app.schemas.reports import ReportArtifact, ReportResponse
from app.schemas.tasks import (
    CreateTaskRequest,
    OrchestrateResult,
    StatusTransitionRequest,
    TaskKind,
    TaskPlanStep,
    TaskRecord,
    TaskStatus,
)
from app.services.orchestrator import OrchestratorService


_ALLOWED_TRANSITIONS: dict[TaskStatus, set[TaskStatus]] = {
    TaskStatus.pending: {TaskStatus.accepted, TaskStatus.cancelled},
    TaskStatus.accepted: {TaskStatus.running, TaskStatus.waiting_approval, TaskStatus.failed, TaskStatus.cancelled},
    TaskStatus.running: {TaskStatus.waiting_approval, TaskStatus.completed, TaskStatus.failed, TaskStatus.cancelled},
    TaskStatus.waiting_approval: {TaskStatus.approved, TaskStatus.rejected, TaskStatus.cancelled},
    TaskStatus.approved: {TaskStatus.running, TaskStatus.completed, TaskStatus.cancelled},
    TaskStatus.rejected: {TaskStatus.cancelled},
    TaskStatus.completed: set(),
    TaskStatus.failed: set(),
    TaskStatus.cancelled: set(),
}


class TaskLifecycleService:
    def __init__(
        self,
        task_store: TaskStore,
        event_store: EventStore,
        approval_store: ApprovalStore,
        orchestrator: OrchestratorService,
        audit_logger: AuditLogger | None = None,
    ) -> None:
        self.task_store = task_store
        self.event_store = event_store
        self.approval_store = approval_store
        self.orchestrator = orchestrator
        self.audit_logger = audit_logger

    def create_task(self, request: CreateTaskRequest) -> OrchestrateResult:
        root_task = TaskRecord(
            task_id=new_id("task"),
            tenant_id=request.tenant_id,
            title=request.title,
            goal=request.goal,
            assigned_agent="orchestrator_agent",
            task_kind=TaskKind.root,
            status=TaskStatus.pending,
            priority=request.priority,
            approval_required=request.approval_required,
            input_payload=request.input_payload,
        )
        self.task_store.save(root_task)
        self._append_event(root_task.task_id, "task.created", None, root_task.status.value, {"title": root_task.title})

        plan = self.orchestrator.build_plan(request.goal)
        child_tasks: list[TaskRecord] = []
        step_to_task_id: dict[int, str] = {}
        for index, step in enumerate(plan, start=1):
            depends_on_ids = []
            if step.depends_on_step and step.depends_on_step in step_to_task_id:
                depends_on_ids.append(step_to_task_id[step.depends_on_step])
            child_task = TaskRecord(
                task_id=new_id("task"),
                parent_task_id=root_task.task_id,
                tenant_id=request.tenant_id,
                title=step.title,
                goal=request.goal,
                assigned_agent=step.assigned_agent,
                task_kind=TaskKind.child,
                status=TaskStatus.pending,
                priority=request.priority,
                approval_required=request.approval_required,
                plan_step=index,
                depends_on_task_ids=depends_on_ids,
                input_payload=request.input_payload,
            )
            self.task_store.save(child_task)
            self._append_event(child_task.task_id, "task.created", None, child_task.status.value, {"plan_step": index})
            child_tasks.append(child_task)
            step_to_task_id[index] = child_task.task_id
        return OrchestrateResult(root_task=root_task, child_tasks=child_tasks, plan=plan)

    def get_task(self, task_id: str) -> TaskRecord:
        task = self.task_store.get(task_id)
        if not task:
            raise HTTPException(status_code=404, detail="任务不存在")
        return task

    def list_children(self, task_id: str) -> list[TaskRecord]:
        return self.task_store.list_by_parent_task_id(task_id)

    def list_events(self, task_id: str) -> list[TaskEventRecord]:
        return self.event_store.list_by_task_id(task_id)

    def get_report(self, task_id: str) -> ReportResponse:
        root_task = self.get_task(task_id)
        if root_task.task_kind == TaskKind.child and root_task.parent_task_id:
            root_task = self.get_task(root_task.parent_task_id)

        report_payload = self._find_report_artifact(root_task.artifacts)
        if report_payload is None:
            children = self.list_children(root_task.task_id)
            for child in children:
                if child.assigned_agent != "report_agent":
                    continue
                report_payload = self._find_report_artifact(child.artifacts)
                if report_payload is not None:
                    break

        if report_payload is None:
            raise HTTPException(status_code=404, detail="报告尚未生成")

        report = ReportArtifact(
            report_type=str(report_payload.get("report_type", "")),
            summary=str(report_payload.get("summary", "")),
            executive_summary=str(report_payload.get("executive_summary", "")),
            sections=report_payload.get("sections", []),
            recommended_actions=report_payload.get("recommended_actions", []),
        )
        if not report.summary or not report.executive_summary:
            raise HTTPException(status_code=422, detail="报告结构不完整")

        return ReportResponse(root_task_id=root_task.task_id, report=report, raw_payload=report_payload)

    def transition_status(self, task_id: str, request: StatusTransitionRequest) -> TaskRecord:
        task = self.get_task(task_id)
        if not request.actor or not request.actor.strip():
            raise HTTPException(status_code=422, detail="actor 为必填审计字段")
        if request.to_status in {TaskStatus.failed, TaskStatus.cancelled, TaskStatus.rejected}:
            if not request.comment or not request.comment.strip():
                raise HTTPException(status_code=422, detail="该状态流转需要填写 comment")
        allowed = _ALLOWED_TRANSITIONS[task.status]
        if request.to_status not in allowed:
            raise HTTPException(status_code=400, detail=f"非法状态流转: {task.status.value} -> {request.to_status.value}")
        old_status = task.status
        task.status = request.to_status
        task.updated_at = datetime.now(UTC)
        if request.artifacts:
            task.artifacts.extend(request.artifacts)
        self.task_store.save(task)
        self._append_event(
            task.task_id,
            f"task.{request.to_status.value}",
            old_status.value,
            task.status.value,
            {"actor": request.actor, "comment": request.comment or ""},
        )
        if task.parent_task_id and request.to_status in {TaskStatus.completed, TaskStatus.failed, TaskStatus.cancelled}:
            self.refresh_parent_status(task.parent_task_id, actor=request.actor)
        return task

    def mark_waiting_approval(self, task_id: str, reason: str, actor: str) -> TaskRecord:
        return self.transition_status(
            task_id,
            StatusTransitionRequest(to_status=TaskStatus.waiting_approval, actor=actor, comment=reason),
        )

    def apply_approval_result(self, approval: ApprovalRecord) -> TaskRecord:
        target_status = TaskStatus.approved if approval.status == ApprovalStatus.approved else TaskStatus.rejected
        return self.transition_status(
            approval.task_id,
            StatusTransitionRequest(to_status=target_status, actor=approval.decided_by or "reviewer", comment=approval.decision_comment),
        )

    def cancel_task(self, task_id: str, actor: str, comment: str) -> TaskRecord:
        task = self.get_task(task_id)
        if task.status == TaskStatus.cancelled:
            return task
        return self.transition_status(
            task_id,
            StatusTransitionRequest(to_status=TaskStatus.cancelled, actor=actor, comment=comment),
        )

    def refresh_parent_status(self, parent_task_id: str, actor: str) -> TaskRecord:
        parent = self.get_task(parent_task_id)
        if parent.status in {TaskStatus.completed, TaskStatus.failed, TaskStatus.cancelled}:
            return parent
        children = self.list_children(parent_task_id)
        if not children:
            return parent
        statuses = {child.status for child in children}
        if TaskStatus.failed in statuses or TaskStatus.cancelled in statuses or TaskStatus.rejected in statuses:
            if parent.status != TaskStatus.failed:
                return self.transition_status(
                    parent_task_id,
                    StatusTransitionRequest(to_status=TaskStatus.failed, actor=actor, comment="子任务失败/取消"),
                )
            return parent
        if statuses and all(status == TaskStatus.completed for status in statuses):
            if parent.status != TaskStatus.completed:
                return self.transition_status(
                    parent_task_id,
                    StatusTransitionRequest(to_status=TaskStatus.completed, actor=actor, comment="子任务全部完成"),
                )
            return parent
        if parent.status == TaskStatus.pending:
            parent = self.transition_status(
                parent_task_id,
                StatusTransitionRequest(to_status=TaskStatus.accepted, actor=actor, comment="子任务开始执行"),
            )
        if parent.status == TaskStatus.accepted:
            return self.transition_status(
                parent_task_id,
                StatusTransitionRequest(to_status=TaskStatus.running, actor=actor, comment="子任务执行中"),
            )
        return parent

    def append_artifacts(self, task_id: str, artifacts: list[dict], actor: str, comment: str) -> TaskRecord:
        task = self.get_task(task_id)
        if not artifacts:
            return task
        task.artifacts.extend(artifacts)
        task.updated_at = datetime.now(UTC)
        self.task_store.save(task)
        self._append_event(
            task.task_id,
            "task.artifacts",
            task.status.value,
            task.status.value,
            {"actor": actor, "comment": comment},
        )
        return task

    def _append_event(
        self,
        task_id: str,
        event_type: str,
        from_status: str | None,
        to_status: str | None,
        payload: dict,
    ) -> None:
        if self.audit_logger:
            self.audit_logger.log_event(
                "task_event",
                {
                    "task_id": task_id,
                    "event_type": event_type,
                    "from_status": from_status,
                    "to_status": to_status,
                    "payload": payload,
                },
            )
        self.event_store.add(
            TaskEventRecord(
                event_id=new_id("evt"),
                task_id=task_id,
                event_type=event_type,
                from_status=from_status,
                to_status=to_status,
                payload=payload,
            )
        )

    @staticmethod
    def _find_report_artifact(artifacts: list[dict]) -> dict | None:
        for artifact in reversed(artifacts or []):
            if artifact.get("artifact_type") == "report":
                return artifact
        return None
