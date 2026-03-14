from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime, timedelta
from typing import Iterable

from fastapi import HTTPException

from app.repositories.base import QueueStore
from app.schemas.common import new_id
from app.schemas.queue import DispatchResult, EnqueueResult, QueueItem, QueueStatus
from app.schemas.tasks import StatusTransitionRequest, TaskKind, TaskPriority, TaskRecord, TaskStatus
from app.services.agent_executor import AgentExecutionService
from app.services.task_lifecycle import TaskLifecycleService


class ExecutionGatewayService:
    def __init__(
        self,
        lifecycle: TaskLifecycleService,
        agent_executor: AgentExecutionService,
        queue_store: QueueStore,
        *,
        queue_max_attempts: int = 3,
        lease_seconds: int = 30,
        retry_backoff: float = 1.0,
        retry_backoff_max: float = 10.0,
        fail_fast: bool = True,
        compensation_enabled: bool = True,
        cancel_pending_on_failure: bool = True,
    ) -> None:
        self.lifecycle = lifecycle
        self.agent_executor = agent_executor
        self.queue_store = queue_store
        self.queue_max_attempts = max(0, queue_max_attempts)
        self.lease_seconds = max(5, lease_seconds)
        self.retry_backoff = max(0.1, retry_backoff)
        self.retry_backoff_max = max(self.retry_backoff, retry_backoff_max)
        self.fail_fast = fail_fast
        self.compensation_enabled = compensation_enabled
        self.cancel_pending_on_failure = cancel_pending_on_failure

    def enqueue_plan(self, root_task_id: str, actor: str = "gateway") -> EnqueueResult:
        root_task = self.lifecycle.get_task(root_task_id)
        if root_task.task_kind != TaskKind.root:
            raise HTTPException(status_code=400, detail="仅根任务允许进入执行网关")

        root_task = self._ensure_root_running(root_task, actor)

        children = self.lifecycle.list_children(root_task_id)
        existing = {item.task_id: item for item in self.queue_store.list_by_parent_task_id(root_task_id)}
        queued_task_ids: list[str] = []
        skipped_task_ids: list[str] = []
        for child in children:
            if child.status in {TaskStatus.completed, TaskStatus.failed, TaskStatus.cancelled}:
                skipped_task_ids.append(child.task_id)
                continue
            if child.task_id in existing and existing[child.task_id].status in {QueueStatus.pending, QueueStatus.leased}:
                skipped_task_ids.append(child.task_id)
                continue
            queue_item = QueueItem(
                queue_id=new_id("queue"),
                task_id=child.task_id,
                parent_task_id=root_task_id,
                tenant_id=child.tenant_id,
                status=QueueStatus.pending,
                priority=_map_priority(child.priority),
                scheduled_at=datetime.now(UTC),
                attempts=0,
                max_attempts=self.queue_max_attempts,
            )
            self.queue_store.enqueue(queue_item)
            queued_task_ids.append(child.task_id)
        return EnqueueResult(
            root_task_id=root_task_id,
            queued_task_ids=queued_task_ids,
            skipped_task_ids=skipped_task_ids,
            pending_count=len(queued_task_ids),
            payload={"root_status": root_task.status.value},
        )

    def dispatch_once(self, worker_id: str, max_items: int, concurrency: int) -> DispatchResult:
        leased = self.queue_store.lease(worker_id, max(1, max_items), self.lease_seconds)
        if not leased:
            return DispatchResult(leased=0, completed=0, failed=0, rescheduled=0, cancelled=0)

        completed = 0
        failed = 0
        rescheduled = 0
        cancelled = 0

        with ThreadPoolExecutor(max_workers=max(1, concurrency)) as executor:
            futures = {executor.submit(self._process_item, item, worker_id): item for item in leased}
            for future in as_completed(futures):
                outcome = future.result()
                if outcome == "completed":
                    completed += 1
                elif outcome == "failed":
                    failed += 1
                elif outcome == "rescheduled":
                    rescheduled += 1
                elif outcome == "cancelled":
                    cancelled += 1

        return DispatchResult(
            leased=len(leased),
            completed=completed,
            failed=failed,
            rescheduled=rescheduled,
            cancelled=cancelled,
        )

    def _process_item(self, item: QueueItem, actor: str) -> str:
        task = self.lifecycle.get_task(item.task_id)
        if task.task_kind == TaskKind.root:
            return self._mark_cancelled(item, "root 任务不允许进入队列")
        if task.status in {TaskStatus.completed, TaskStatus.failed, TaskStatus.cancelled}:
            return self._mark_completed(item, "任务已终态")

        if not self._dependencies_ready(task.depends_on_task_ids):
            return self._reschedule(item, "依赖未完成")

        if task.status == TaskStatus.waiting_approval:
            return self._reschedule(item, "等待审批")

        if task.status == TaskStatus.approved:
            task = self.lifecycle.transition_status(
                task.task_id,
                StatusTransitionRequest(to_status=TaskStatus.running, actor=actor, comment="审批通过自动执行"),
            )

        result = self.agent_executor.execute_task(task.task_id, actor=actor)
        if result.status == TaskStatus.completed:
            if result.parent_task_id:
                self.lifecycle.refresh_parent_status(result.parent_task_id, actor=actor)
            return self._mark_completed(item, "任务完成")

        if item.attempts < item.max_attempts:
            return self._reschedule(item, "执行失败，自动重试")

        if self.compensation_enabled:
            self._apply_compensation(result, actor=actor)
        if result.parent_task_id:
            self.lifecycle.refresh_parent_status(result.parent_task_id, actor=actor)
        return self._mark_failed(item, "执行失败")

    def _dependencies_ready(self, dependencies: Iterable[str]) -> bool:
        for dep_id in dependencies:
            dep = self.lifecycle.get_task(dep_id)
            if dep.status != TaskStatus.completed:
                return False
        return True

    def _reschedule(self, item: QueueItem, reason: str) -> str:
        delay = min(self.retry_backoff * (2 ** max(item.attempts - 1, 0)), self.retry_backoff_max)
        item.status = QueueStatus.pending
        item.locked_by = None
        item.locked_until = None
        item.last_error = reason
        item.scheduled_at = datetime.now(UTC) + timedelta(seconds=delay)
        item.updated_at = datetime.now(UTC)
        self.queue_store.save(item)
        return "rescheduled"

    def _mark_completed(self, item: QueueItem, reason: str) -> str:
        item.status = QueueStatus.completed
        item.locked_by = None
        item.locked_until = None
        item.last_error = reason
        item.updated_at = datetime.now(UTC)
        self.queue_store.save(item)
        return "completed"

    def _mark_failed(self, item: QueueItem, reason: str) -> str:
        item.status = QueueStatus.failed
        item.locked_by = None
        item.locked_until = None
        item.last_error = reason
        item.updated_at = datetime.now(UTC)
        self.queue_store.save(item)
        return "failed"

    def _mark_cancelled(self, item: QueueItem, reason: str) -> str:
        item.status = QueueStatus.cancelled
        item.locked_by = None
        item.locked_until = None
        item.last_error = reason
        item.updated_at = datetime.now(UTC)
        self.queue_store.save(item)
        return "cancelled"

    def _ensure_root_running(self, root_task: TaskRecord, actor: str) -> TaskRecord:
        if root_task.status == TaskStatus.pending:
            root_task = self.lifecycle.transition_status(
                root_task.task_id,
                StatusTransitionRequest(to_status=TaskStatus.accepted, actor=actor, comment="执行网关接单"),
            )
        if root_task.status == TaskStatus.accepted:
            root_task = self.lifecycle.transition_status(
                root_task.task_id,
                StatusTransitionRequest(to_status=TaskStatus.running, actor=actor, comment="执行网关启动"),
            )
        return root_task

    def _apply_compensation(self, failed_task: TaskRecord, actor: str) -> None:
        parent_task_id = failed_task.parent_task_id
        if not parent_task_id:
            return
        if self.cancel_pending_on_failure:
            cancelled = self.queue_store.cancel_by_parent_task_id(parent_task_id, "补偿取消剩余任务")
            children = self.lifecycle.list_children(parent_task_id)
            for child in children:
                if child.status in {TaskStatus.pending, TaskStatus.accepted}:
                    self.lifecycle.cancel_task(child.task_id, actor=actor, comment="补偿取消剩余任务")
            if self.fail_fast:
                try:
                    self.lifecycle.transition_status(
                        parent_task_id,
                        StatusTransitionRequest(
                            to_status=TaskStatus.failed,
                            actor=actor,
                            comment="执行失败触发补偿",
                            artifacts=[
                                {
                                    "artifact_type": "compensation",
                                    "payload": {
                                        "failed_task_id": failed_task.task_id,
                                        "cancelled_queue_items": cancelled,
                                    },
                                }
                            ],
                        ),
                    )
                except HTTPException:
                    pass


def _map_priority(priority: TaskPriority) -> str:
    if priority == TaskPriority.high:
        return "high"
    if priority == TaskPriority.low:
        return "low"
    return "medium"
