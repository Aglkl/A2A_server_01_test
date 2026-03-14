from concurrent.futures import ThreadPoolExecutor, as_completed
import time

from fastapi import HTTPException

from app.mcp.http_client import ProviderResponseError
from app.schemas.tasks import StatusTransitionRequest, TaskKind, TaskRecord, TaskStatus
from app.services.agent_registry import AgentRegistryService
from app.services.content_agent import ContentAgentService
from app.services.data_agent import DataAgentService
from app.services.marketing_agent import MarketingAgentService
from app.services.notify_service import NotifyService
from app.services.product_ops_agent import ProductOpsAgentService
from app.services.report_agent import ReportAgentService
from app.services.service_qc_agent import ServiceQCAgentService
from app.services.task_lifecycle import TaskLifecycleService


class AgentExecutionService:
    def __init__(
        self,
        lifecycle: TaskLifecycleService,
        registry: AgentRegistryService,
        data_agent_service: DataAgentService,
        product_ops_agent: ProductOpsAgentService,
        marketing_agent: MarketingAgentService,
        service_qc_agent: ServiceQCAgentService,
        content_agent: ContentAgentService,
        report_agent: ReportAgentService,
        notify_service: NotifyService,
        max_concurrency: int = 1,
        max_retries: int = 0,
        retry_backoff: float = 0.5,
        retry_backoff_max: float = 2.0,
        fail_fast: bool = True,
    ) -> None:
        self.lifecycle = lifecycle
        self.registry = registry
        self.data_agent_service = data_agent_service
        self.product_ops_agent = product_ops_agent
        self.marketing_agent = marketing_agent
        self.service_qc_agent = service_qc_agent
        self.content_agent = content_agent
        self.report_agent = report_agent
        self.notify_service = notify_service
        self.max_concurrency = max(1, max_concurrency)
        self.max_retries = max(0, max_retries)
        self.retry_backoff = retry_backoff
        self.retry_backoff_max = retry_backoff_max
        self.fail_fast = fail_fast

    def execute_task(self, task_id: str, actor: str = "system") -> TaskRecord:
        task = self.lifecycle.get_task(task_id)
        if task.task_kind == TaskKind.root:
            raise HTTPException(status_code=400, detail="根任务不能直接执行，请使用执行计划接口")
        card = self.registry.get_agent(task.assigned_agent)
        if not card:
            raise HTTPException(status_code=404, detail="任务关联的 Agent 未注册")
        if not card.supports_local_execution:
            raise HTTPException(status_code=409, detail=f"当前仅支持本地执行 {task.assigned_agent}，其他 Agent 尚未接入")

        if task.status == TaskStatus.pending:
            task = self.lifecycle.transition_status(
                task_id,
                StatusTransitionRequest(to_status=TaskStatus.accepted, actor=actor, comment="Agent 已接单"),
            )
        if task.status == TaskStatus.accepted:
            task = self.lifecycle.transition_status(
                task_id,
                StatusTransitionRequest(to_status=TaskStatus.running, actor=actor, comment="Agent 开始执行"),
            )
        if task.status != TaskStatus.running:
            raise HTTPException(status_code=400, detail=f"任务当前状态为 {task.status.value}，不能执行")

        context = self._build_context(task)
        attempt = 0
        while True:
            try:
                artifact = self._dispatch(task, context)
                return self.lifecycle.transition_status(
                    task_id,
                    StatusTransitionRequest(
                        to_status=TaskStatus.completed,
                        actor=actor,
                        comment="Agent 执行完成",
                        artifacts=[artifact],
                    ),
                )
            except Exception as exc:
                if attempt < self.max_retries:
                    time.sleep(self._retry_delay(attempt))
                    attempt += 1
                    continue
                error_artifact = self._build_error_artifact(exc)
                return self._fail_task(task, actor=actor, comment="Agent 执行失败", error_artifact=error_artifact)

    def execute_plan(self, root_task_id: str, actor: str = "system") -> TaskRecord:
        root_task = self.lifecycle.get_task(root_task_id)
        if root_task.task_kind != TaskKind.root:
            raise HTTPException(status_code=400, detail="仅根任务允许执行计划")

        if root_task.status == TaskStatus.pending:
            root_task = self.lifecycle.transition_status(
                root_task_id,
                StatusTransitionRequest(to_status=TaskStatus.accepted, actor=actor, comment="编排已接单"),
            )
        if root_task.status == TaskStatus.accepted:
            root_task = self.lifecycle.transition_status(
                root_task_id,
                StatusTransitionRequest(to_status=TaskStatus.running, actor=actor, comment="编排开始执行"),
            )

        children = self.lifecycle.list_children(root_task_id)
        child_map = {task.task_id: task for task in children}
        pending = {task.task_id for task in children if task.status in {TaskStatus.pending, TaskStatus.accepted}}
        failed_tasks: list[TaskRecord] = []

        while pending:
            progressed = False
            ready_tasks = []
            for task_id in list(pending):
                task = child_map[task_id]
                if task.depends_on_task_ids and any(
                    child_map[dep].status != TaskStatus.completed for dep in task.depends_on_task_ids if dep in child_map
                ):
                    continue
                ready_tasks.append(task)

            if ready_tasks:
                progressed = True
                if self.max_concurrency <= 1 or len(ready_tasks) == 1:
                    for task in ready_tasks:
                        completed = self.execute_task(task.task_id, actor=actor)
                        child_map[task.task_id] = completed
                        pending.discard(task.task_id)
                        if completed.status == TaskStatus.failed:
                            failed_tasks.append(completed)
                            if self.fail_fast:
                                pending.clear()
                                break
                else:
                    with ThreadPoolExecutor(max_workers=self.max_concurrency) as executor:
                        futures = {
                            executor.submit(self.execute_task, task.task_id, actor=actor): task.task_id
                            for task in ready_tasks
                        }
                        for future in as_completed(futures):
                            task_id = futures[future]
                            try:
                                completed = future.result()
                            except Exception as exc:  # pragma: no cover - 防御性处理
                                completed = self._fail_task(
                                    child_map[task_id],
                                    actor=actor,
                                    comment="执行器异常",
                                    error_artifact=self._build_error_artifact(exc),
                                )
                            child_map[task_id] = completed
                            pending.discard(task_id)
                            if completed.status == TaskStatus.failed:
                                failed_tasks.append(completed)
                                if self.fail_fast:
                                    pending.clear()
                                    break
            if not progressed:
                break

        if failed_tasks:
            summary = {
                "failed_task_ids": [task.task_id for task in failed_tasks],
                "failed_agents": [task.assigned_agent for task in failed_tasks],
            }
            current_root = self.lifecycle.get_task(root_task_id)
            if current_root.status == TaskStatus.failed:
                return current_root
            return self.lifecycle.transition_status(
                root_task_id,
                StatusTransitionRequest(
                    to_status=TaskStatus.failed,
                    actor=actor,
                    comment="执行计划失败",
                    artifacts=[{"artifact_type": "execution_failure", "payload": summary}],
                ),
            )

        if pending:
            current_root = self.lifecycle.get_task(root_task_id)
            if current_root.status == TaskStatus.failed:
                return current_root
            return self.lifecycle.transition_status(
                root_task_id,
                StatusTransitionRequest(
                    to_status=TaskStatus.failed,
                    actor=actor,
                    comment="存在未满足依赖的子任务，无法完成执行计划",
                    artifacts=[{"artifact_type": "execution_blocked", "payload": {"pending": list(pending)}}],
                ),
            )

        report_artifact = None
        for task in child_map.values():
            if task.assigned_agent == "report_agent" and task.artifacts:
                report_artifact = task.artifacts[-1]
                break

        if report_artifact:
            notify_payload = self.notify_service.notify_task_result(
                title=f"运营报告已生成: {root_task.title}",
                content=self._format_report_notification(report_artifact),
            )
            current_root = self.lifecycle.get_task(root_task_id)
            artifacts = [report_artifact, {"artifact_type": "notification", "payload": notify_payload}]
            if current_root.status == TaskStatus.completed:
                root_task = self.lifecycle.append_artifacts(
                    root_task_id,
                    artifacts,
                    actor=actor,
                    comment="执行计划已完成（补充报告与通知）",
                )
            else:
                root_task = self.lifecycle.transition_status(
                    root_task_id,
                    StatusTransitionRequest(
                        to_status=TaskStatus.completed,
                        actor=actor,
                        comment="执行计划已完成",
                        artifacts=artifacts,
                    ),
                )
        else:
            current_root = self.lifecycle.get_task(root_task_id)
            if current_root.status == TaskStatus.completed:
                root_task = current_root
            else:
                root_task = self.lifecycle.transition_status(
                    root_task_id,
                    StatusTransitionRequest(to_status=TaskStatus.completed, actor=actor, comment="执行计划已完成"),
                )
        return root_task

    def _dispatch(self, task: TaskRecord, context: dict) -> dict:
        if task.assigned_agent == "data_agent":
            return self.data_agent_service.execute(task)
        if task.assigned_agent == "product_ops_agent":
            return self.product_ops_agent.execute(task, context)
        if task.assigned_agent == "marketing_agent":
            return self.marketing_agent.execute(task, context)
        if task.assigned_agent == "service_qc_agent":
            return self.service_qc_agent.execute(task, context)
        if task.assigned_agent == "content_agent":
            return self.content_agent.execute(task, context)
        if task.assigned_agent == "report_agent":
            return self.report_agent.execute(task, context)
        raise HTTPException(status_code=409, detail=f"Agent {task.assigned_agent} 尚未实现执行器")

    def _build_context(self, task: TaskRecord) -> dict:
        context: dict = {}
        if not task.parent_task_id:
            return context
        siblings = self.lifecycle.list_children(task.parent_task_id)
        for sibling in siblings:
            if sibling.artifacts:
                context[sibling.assigned_agent] = sibling.artifacts[-1]
        return context

    def _retry_delay(self, attempt: int) -> float:
        return min(self.retry_backoff * (2**attempt), self.retry_backoff_max)

    def _build_error_artifact(self, exc: Exception) -> dict:
        if isinstance(exc, ProviderResponseError):
            return {"artifact_type": "error", "code": exc.code, "message": exc.message}
        if isinstance(exc, HTTPException):
            return {"artifact_type": "error", "code": "http_error", "message": str(exc.detail)}
        return {"artifact_type": "error", "code": "unhandled_error", "message": str(exc)}

    def _format_report_notification(self, report_artifact: dict) -> str:
        lines = []
        summary = report_artifact.get("summary")
        if summary:
            lines.append(f"摘要: {summary}")
        executive = report_artifact.get("executive_summary")
        if executive:
            lines.append(f"核心结论: {executive}")
        actions = report_artifact.get("recommended_actions")
        if isinstance(actions, list) and actions:
            lines.append("建议动作:")
            for idx, item in enumerate(actions, start=1):
                lines.append(f"{idx}. {item}")
        return "\n".join(lines) if lines else "报告已生成"

    def _fail_task(self, task: TaskRecord, actor: str, comment: str, error_artifact: dict) -> TaskRecord:
        current = self.lifecycle.get_task(task.task_id)
        if current.status == TaskStatus.pending:
            current = self.lifecycle.transition_status(
                current.task_id,
                StatusTransitionRequest(to_status=TaskStatus.accepted, actor=actor, comment="自动接单"),
            )
        if current.status == TaskStatus.accepted:
            return self.lifecycle.transition_status(
                current.task_id,
                StatusTransitionRequest(to_status=TaskStatus.failed, actor=actor, comment=comment, artifacts=[error_artifact]),
            )
        if current.status == TaskStatus.running:
            return self.lifecycle.transition_status(
                current.task_id,
                StatusTransitionRequest(to_status=TaskStatus.failed, actor=actor, comment=comment, artifacts=[error_artifact]),
            )
        return current
