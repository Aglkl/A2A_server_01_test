from fastapi import APIRouter, Depends, HTTPException, Request

from app.core.config import settings
from app.schemas.agents import AgentCard
from app.schemas.approvals import ApprovalActionRecord, ApprovalDecisionRequest, ApprovalRecord, CreateApprovalRequest
from app.schemas.events import TaskEventRecord
from app.schemas.queue import DispatchResult, EnqueueResult, QueueItem
from app.schemas.reports import ReportResponse
from app.schemas.tasks import CreateTaskRequest, OrchestrateResult, StatusTransitionRequest, TaskRecord
from app.mcp.http_client import ProviderResponseError
from app.services.agent_executor import AgentExecutionService
from app.services.agent_registry import AgentRegistryService
from app.services.approval import ApprovalService
from app.services.execution_gateway import ExecutionGatewayService
from app.services.task_lifecycle import TaskLifecycleService

router = APIRouter(prefix="/api/v1")


def _assert_tenant(request: Request, tenant_id: str) -> None:
    if not settings.auth_enabled:
        return
    request_tenant = getattr(request.state, "tenant_id", "")
    if request_tenant and request_tenant != tenant_id:
        raise HTTPException(status_code=403, detail="tenant mismatch")


def get_lifecycle() -> TaskLifecycleService:
    from app.main import app

    return app.state.task_lifecycle


def get_approval_service() -> ApprovalService:
    from app.main import app

    return app.state.approval_service


def get_agent_registry() -> AgentRegistryService:
    from app.main import app

    return app.state.agent_registry


def get_agent_execution_service() -> AgentExecutionService:
    from app.main import app

    return app.state.agent_execution_service


def get_execution_gateway() -> ExecutionGatewayService:
    from app.main import app

    return app.state.execution_gateway


def get_queue_store():
    from app.main import app

    return app.state.queue_store


def get_providers() -> dict[str, object]:
    from app.main import app

    return app.state.providers


@router.post("/tasks", response_model=OrchestrateResult)
def create_task(
    payload: CreateTaskRequest,
    request: Request,
    lifecycle: TaskLifecycleService = Depends(get_lifecycle),
) -> OrchestrateResult:
    _assert_tenant(request, payload.tenant_id)
    return lifecycle.create_task(payload)


@router.get("/tasks/{task_id}", response_model=TaskRecord)
def get_task(task_id: str, request: Request, lifecycle: TaskLifecycleService = Depends(get_lifecycle)) -> TaskRecord:
    task = lifecycle.get_task(task_id)
    _assert_tenant(request, task.tenant_id)
    return task


@router.get("/tasks/{task_id}/children", response_model=list[TaskRecord])
def list_children(task_id: str, request: Request, lifecycle: TaskLifecycleService = Depends(get_lifecycle)) -> list[TaskRecord]:
    children = lifecycle.list_children(task_id)
    if children:
        _assert_tenant(request, children[0].tenant_id)
    return children


@router.get("/tasks/{task_id}/events", response_model=list[TaskEventRecord])
def list_events(task_id: str, request: Request, lifecycle: TaskLifecycleService = Depends(get_lifecycle)) -> list[TaskEventRecord]:
    task = lifecycle.get_task(task_id)
    _assert_tenant(request, task.tenant_id)
    return lifecycle.list_events(task_id)


@router.get("/tasks/{task_id}/report", response_model=ReportResponse)
def get_report(task_id: str, request: Request, lifecycle: TaskLifecycleService = Depends(get_lifecycle)) -> ReportResponse:
    task = lifecycle.get_task(task_id)
    _assert_tenant(request, task.tenant_id)
    return lifecycle.get_report(task_id)


@router.post("/tasks/{task_id}/status", response_model=TaskRecord)
def transition_task_status(
    task_id: str,
    payload: StatusTransitionRequest,
    request: Request,
    lifecycle: TaskLifecycleService = Depends(get_lifecycle),
) -> TaskRecord:
    task = lifecycle.get_task(task_id)
    _assert_tenant(request, task.tenant_id)
    return lifecycle.transition_status(task_id, payload)


@router.post("/tasks/{task_id}/execute", response_model=TaskRecord)
def execute_task(
    task_id: str,
    request: Request,
    actor: str = "local_executor",
    executor: AgentExecutionService = Depends(get_agent_execution_service),
) -> TaskRecord:
    task = executor.lifecycle.get_task(task_id)
    _assert_tenant(request, task.tenant_id)
    return executor.execute_task(task_id=task_id, actor=actor)


@router.post("/tasks/{task_id}/execute-plan", response_model=TaskRecord)
def execute_plan(
    task_id: str,
    request: Request,
    actor: str = "local_executor",
    executor: AgentExecutionService = Depends(get_agent_execution_service),
) -> TaskRecord:
    task = executor.lifecycle.get_task(task_id)
    _assert_tenant(request, task.tenant_id)
    return executor.execute_plan(root_task_id=task_id, actor=actor)


@router.post("/tasks/{task_id}/enqueue", response_model=EnqueueResult)
def enqueue_task_plan(
    task_id: str,
    request: Request,
    actor: str = "gateway",
    gateway: ExecutionGatewayService = Depends(get_execution_gateway),
) -> EnqueueResult:
    task = gateway.lifecycle.get_task(task_id)
    _assert_tenant(request, task.tenant_id)
    return gateway.enqueue_plan(task_id, actor=actor)


@router.post("/approvals", response_model=ApprovalRecord)
def create_approval(
    payload: CreateApprovalRequest,
    request: Request,
    service: ApprovalService = Depends(get_approval_service),
) -> ApprovalRecord:
    _assert_tenant(request, payload.tenant_id)
    return service.create_approval(payload)


@router.get("/approvals/{approval_id}", response_model=ApprovalRecord)
def get_approval(
    approval_id: str,
    request: Request,
    service: ApprovalService = Depends(get_approval_service),
) -> ApprovalRecord:
    record = service.get_approval(approval_id)
    _assert_tenant(request, record.tenant_id)
    return record


@router.post("/approvals/{approval_id}/decision", response_model=ApprovalRecord)
def decide_approval(
    approval_id: str,
    payload: ApprovalDecisionRequest,
    request: Request,
    service: ApprovalService = Depends(get_approval_service),
) -> ApprovalRecord:
    record = service.get_approval(approval_id)
    _assert_tenant(request, record.tenant_id)
    return service.decide(approval_id, payload)


@router.get("/agents", response_model=list[AgentCard])
def list_agents(registry: AgentRegistryService = Depends(get_agent_registry)) -> list[AgentCard]:
    return registry.list_agents()


@router.get("/approvals/{approval_id}/actions", response_model=list[ApprovalActionRecord])
def list_approval_actions(
    approval_id: str,
    request: Request,
    service: ApprovalService = Depends(get_approval_service),
) -> list[ApprovalActionRecord]:
    record = service.get_approval(approval_id)
    _assert_tenant(request, record.tenant_id)
    return service.list_actions(approval_id)


@router.get("/providers/health")
def provider_health(providers: dict[str, object] = Depends(get_providers)) -> dict[str, object]:
    results: dict[str, object] = {}
    for name, provider in providers.items():
        meta = {
            "provider_name": getattr(provider, "provider_name", None),
            "mode": getattr(provider, "mode", None),
        }
        try:
            if hasattr(provider, "probe"):
                payload = provider.probe()
                results[name] = {"status": "ok", "provider": meta, "payload": payload}
            else:
                results[name] = {"status": "unknown", "provider": meta}
        except ProviderResponseError as exc:
            results[name] = {"status": "error", "provider": meta, "error": {"code": exc.code, "message": exc.message}}
        except Exception as exc:  # pragma: no cover - 真实网络异常
            results[name] = {
                "status": "error",
                "provider": meta,
                "error": {"code": "provider_unavailable", "message": str(exc)},
            }
    return {"status": "ok", "providers": results}


@router.post("/execution/dispatch", response_model=DispatchResult)
def dispatch_execution_queue(
    max_tasks: int = 10,
    concurrency: int = 4,
    worker_id: str = "manual_dispatch",
    gateway: ExecutionGatewayService = Depends(get_execution_gateway),
) -> DispatchResult:
    return gateway.dispatch_once(worker_id=worker_id, max_items=max_tasks, concurrency=max(1, concurrency))


@router.get("/execution/queue/{parent_task_id}", response_model=list[QueueItem])
def list_queue_items(
    parent_task_id: str,
    request: Request,
    queue_store=Depends(get_queue_store),
) -> list[QueueItem]:
    items = queue_store.list_by_parent_task_id(parent_task_id)
    if items:
        _assert_tenant(request, items[0].tenant_id)
    return items
