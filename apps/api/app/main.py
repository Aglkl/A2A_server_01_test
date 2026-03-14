import json
import logging
import os
import time
from uuid import uuid4
from pathlib import Path
import jwt
from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from starlette.responses import FileResponse, JSONResponse, Response

from app.api.routes import router
from app.core.config import settings
from app.core.database import MySQLDatabase, MySQLUnavailableError
from app.core.metrics import MetricsStore
from app.core.audit import AuditLogger
from app.core.llm_config import load_llm_settings
from app.llm.client import LLMClient
from app.mcp.ads_tools import build_ads_platform_tools
from app.mcp.customer_service_tools import build_customer_service_tools
from app.mcp.ecommerce_tools import build_ecommerce_platform_tools
from app.mcp.knowledge_tools import build_knowledge_base_tools
from app.mcp.notify_tools import build_notify_tools
from app.repositories.in_memory import InMemoryApprovalStore, InMemoryEventStore, InMemoryQueueStore, InMemoryTaskStore
from app.repositories.mysql_store import MySQLApprovalStore, MySQLEventStore, MySQLQueueStore, MySQLTaskStore
from app.services.agent_executor import AgentExecutionService
from app.services.agent_registry import AgentRegistryService
from app.services.approval import ApprovalService
from app.services.content_agent import ContentAgentService
from app.services.data_agent import DataAgentService
from app.services.marketing_agent import MarketingAgentService
from app.services.notify_service import NotifyService
from app.services.orchestrator import OrchestratorService
from app.services.product_ops_agent import ProductOpsAgentService
from app.services.report_agent import ReportAgentService
from app.services.service_qc_agent import ServiceQCAgentService
from app.services.execution_gateway import ExecutionGatewayService
from app.services.execution_worker import ExecutionWorker
from app.services.task_lifecycle import TaskLifecycleService

app = FastAPI(title=settings.app_name)
logger = logging.getLogger("operator_hub")

_auth_allowlist_raw = [path.strip() for path in settings.auth_allowlist_paths.split(",") if path.strip()]
_auth_allowlist_exact = {path for path in _auth_allowlist_raw if not path.endswith("*")}
_auth_allowlist_prefix = [path[:-1] for path in _auth_allowlist_raw if path.endswith("*")]
_auth_keys = {key.strip() for key in settings.auth_api_keys.split(",") if key.strip()}
_metrics = MetricsStore() if settings.metrics_enabled else None


def _is_allowlisted(path: str) -> bool:
    if path in _auth_allowlist_exact:
        return True
    for prefix in _auth_allowlist_prefix:
        if path.startswith(prefix):
            return True
    return False


def _parse_tenant_map(value: str) -> dict[str, set[str]]:
    mapping: dict[str, set[str]] = {}
    for entry in value.split(","):
        entry = entry.strip()
        if not entry:
            continue
        if ":" in entry:
            key, tenants = entry.split(":", 1)
        elif "=" in entry:
            key, tenants = entry.split("=", 1)
        else:
            continue
        key = key.strip()
        tenant_list = {item.strip() for item in tenants.split("|") if item.strip()}
        if key:
            mapping[key] = tenant_list
    return mapping


_tenant_map = _parse_tenant_map(settings.auth_tenant_keys)


@app.middleware("http")
async def request_context_middleware(request: Request, call_next):
    request_id = request.headers.get("X-Request-Id") or f"req_{uuid4().hex[:12]}"
    trace_id = request.headers.get("X-Trace-Id") or request_id
    request.state.request_id = request_id
    request.state.trace_id = trace_id

    if settings.auth_enabled and not _is_allowlisted(request.url.path):
        tenant_id = ""
        if settings.auth_jwt_enabled:
            auth_header = request.headers.get("Authorization", "")
            if auth_header.startswith("Bearer "):
                token = auth_header[len("Bearer ") :].strip()
                try:
                    options = {"verify_aud": bool(settings.auth_jwt_audience)}
                    decoded = jwt.decode(
                        token,
                        settings.auth_jwt_secret,
                        algorithms=[settings.auth_jwt_alg],
                        audience=settings.auth_jwt_audience or None,
                        issuer=settings.auth_jwt_issuer or None,
                        options=options,
                    )
                    tenant_id = str(decoded.get(settings.auth_jwt_tenant_claim, "")).strip()
                    if not tenant_id:
                        return JSONResponse(status_code=401, content={"detail": "missing tenant claim"})
                    request.state.tenant_id = tenant_id
                    request.state.subject = str(decoded.get(settings.auth_jwt_subject_claim, "")).strip()
                except jwt.PyJWTError:
                    return JSONResponse(status_code=401, content={"detail": "invalid token"})

        if not tenant_id:
            api_key = request.headers.get(settings.auth_header, "")
            tenant_id = request.headers.get(settings.auth_tenant_header, "")
            if not api_key or api_key not in _auth_keys:
                return JSONResponse(status_code=401, content={"detail": "unauthorized"})
            if not tenant_id:
                return JSONResponse(status_code=401, content={"detail": "missing tenant header"})
            if _tenant_map:
                allowed = _tenant_map.get(api_key, set())
                if allowed and tenant_id not in allowed:
                    return JSONResponse(status_code=403, content={"detail": "tenant not allowed"})
            request.state.tenant_id = tenant_id

    start = time.time()
    response = await call_next(request)
    duration_ms = (time.time() - start) * 1000
    response.headers["X-Request-Id"] = request_id
    response.headers["X-Trace-Id"] = trace_id
    log_payload = {
        "event": "http_request",
        "method": request.method,
        "path": request.url.path,
        "status": response.status_code,
        "duration_ms": round(duration_ms, 1),
        "request_id": request_id,
        "trace_id": trace_id,
    }
    if hasattr(request.state, "tenant_id"):
        log_payload["tenant_id"] = request.state.tenant_id
    if hasattr(request.state, "subject") and request.state.subject:
        log_payload["subject"] = request.state.subject
    logger.info(json.dumps(log_payload, ensure_ascii=True))
    if _metrics:
        _metrics.observe(request.url.path, response.status_code, duration_ms, settings.slow_request_ms)
        if duration_ms >= settings.slow_request_ms:
            logger.warning(json.dumps({**log_payload, "event": "slow_request"}, ensure_ascii=True))
        if response.status_code >= 500:
            logger.error(json.dumps({**log_payload, "event": "server_error"}, ensure_ascii=True))
    return response


def _resolve_sql_path() -> str:
    sql_path = Path(settings.mysql_init_sql_path)
    if sql_path.is_absolute():
        return str(sql_path)
    project_root = Path(__file__).resolve().parents[3]
    return str(project_root / sql_path)


def _build_persistence():
    storage_backend = settings.storage_backend.lower()
    mysql_settings = settings.model_copy(update={"mysql_init_sql_path": _resolve_sql_path()})

    if storage_backend == "inmemory":
        return InMemoryTaskStore(), InMemoryEventStore(), InMemoryApprovalStore(), None, "inmemory", None

    try:
        database = MySQLDatabase(mysql_settings)
        if mysql_settings.mysql_init_schema:
            database.ensure_schema()
        return MySQLTaskStore(database), MySQLEventStore(database), MySQLApprovalStore(database), database, "mysql", None
    except Exception as exc:  # pragma: no cover - 测试默认走内存回退
        if storage_backend == "mysql":
            raise MySQLUnavailableError(f"MySQL 仓储初始化失败: {exc}") from exc
        return InMemoryTaskStore(), InMemoryEventStore(), InMemoryApprovalStore(), None, "inmemory", str(exc)


def _build_queue_store(database, storage_backend: str):
    queue_backend = settings.execution_queue_backend.lower()
    if queue_backend == "inmemory":
        return InMemoryQueueStore(), "inmemory", None
    if queue_backend == "mysql":
        if database is None:
            raise MySQLUnavailableError("执行队列配置为 mysql 但数据库不可用")
        return MySQLQueueStore(database), "mysql", None
    if storage_backend == "mysql" and database is not None:
        return MySQLQueueStore(database), "mysql", None
    return InMemoryQueueStore(), "inmemory", None


_task_store, _event_store, _approval_store, _database, _storage_backend, _storage_error = _build_persistence()
try:
    _queue_store, _queue_backend, _queue_error = _build_queue_store(_database, _storage_backend)
except Exception as exc:  # pragma: no cover
    _queue_store, _queue_backend, _queue_error = InMemoryQueueStore(), "inmemory", str(exc)
_orchestrator = OrchestratorService()
_audit_logger = AuditLogger(
    enabled=settings.audit_log_enabled,
    path=settings.audit_log_path,
    webhook_url=settings.audit_log_webhook_url,
    webhook_timeout=settings.audit_log_webhook_timeout,
)
_task_lifecycle = TaskLifecycleService(_task_store, _event_store, _approval_store, _orchestrator, audit_logger=_audit_logger)
_approval_service = ApprovalService(_approval_store, _task_lifecycle, audit_logger=_audit_logger)
_agent_registry = AgentRegistryService()
_ecommerce_tools = build_ecommerce_platform_tools(settings)
_ads_tools = build_ads_platform_tools(settings)
_customer_service_tools = build_customer_service_tools(settings)
_knowledge_tools = build_knowledge_base_tools(settings)
_notify_tools = build_notify_tools(settings)
_llm_settings = load_llm_settings()
_llm_client = LLMClient(_llm_settings) if _llm_settings else None

_data_agent_service = DataAgentService(_ecommerce_tools, _ads_tools, _customer_service_tools)
_product_ops_agent = ProductOpsAgentService(_llm_client)
_marketing_agent = MarketingAgentService(_knowledge_tools, _llm_client)
_service_qc_agent = ServiceQCAgentService(_llm_client)
_content_agent = ContentAgentService(_llm_client)
_report_agent = ReportAgentService(_llm_client)
_default_receivers = [item for item in settings.notify_default_receivers.split(",") if item]
_notify_service = NotifyService(
    _notify_tools,
    default_channel=settings.notify_default_channel,
    fallback_channel=settings.notify_fallback_channel,
    default_receivers=_default_receivers,
    feishu_webhook_url=settings.notify_feishu_webhook_url,
    feishu_webhook_secret=settings.notify_feishu_webhook_secret,
)
_agent_execution_service = AgentExecutionService(
    _task_lifecycle,
    _agent_registry,
    _data_agent_service,
    _product_ops_agent,
    _marketing_agent,
    _service_qc_agent,
    _content_agent,
    _report_agent,
    _notify_service,
    max_concurrency=settings.execution_max_concurrency,
    max_retries=settings.execution_max_retries,
    retry_backoff=settings.execution_retry_backoff,
    retry_backoff_max=settings.execution_retry_backoff_max,
    fail_fast=settings.execution_fail_fast,
)
_execution_gateway = ExecutionGatewayService(
    _task_lifecycle,
    _agent_execution_service,
    _queue_store,
    queue_max_attempts=settings.execution_queue_max_attempts,
    lease_seconds=settings.execution_queue_lease_seconds,
    retry_backoff=settings.execution_retry_backoff,
    retry_backoff_max=settings.execution_retry_backoff_max,
    fail_fast=settings.execution_fail_fast,
    compensation_enabled=settings.execution_compensation_enabled,
    cancel_pending_on_failure=settings.execution_compensation_cancel_pending,
)
_worker_id = settings.execution_worker_id or f"worker_{os.getpid()}"
_execution_worker = ExecutionWorker(
    _execution_gateway,
    worker_id=_worker_id,
    poll_interval=settings.execution_queue_poll_interval,
    batch_size=max(1, settings.execution_max_concurrency),
    concurrency=settings.execution_worker_concurrency,
)

app.state.task_lifecycle = _task_lifecycle
app.state.approval_service = _approval_service
app.state.agent_registry = _agent_registry
app.state.agent_execution_service = _agent_execution_service
app.state.notify_service = _notify_service
app.state.storage_backend = _storage_backend
app.state.storage_error = _storage_error
app.state.queue_store = _queue_store
app.state.queue_backend = _queue_backend
app.state.queue_error = _queue_error
app.state.execution_gateway = _execution_gateway
app.state.execution_worker = _execution_worker
_ecommerce_base_url = (
    getattr(_ecommerce_tools, "base_url", None)
    or settings.ecommerce_api_base_url
    or settings.ecommerce_fakestore_base_url
    or None
)
app.state.ecommerce_provider = {
    "provider_name": _ecommerce_tools.provider_name,
    "mode": _ecommerce_tools.mode,
    "base_url": _ecommerce_base_url,
}
app.state.ads_provider = {
    "provider_name": _ads_tools.provider_name,
    "mode": _ads_tools.mode,
    "base_url": settings.ads_api_base_url or None,
}
app.state.customer_service_provider = {
    "provider_name": _customer_service_tools.provider_name,
    "mode": _customer_service_tools.mode,
    "base_url": settings.customer_service_api_base_url or None,
}
app.state.knowledge_provider = {
    "provider_name": _knowledge_tools.provider_name,
    "mode": _knowledge_tools.mode,
    "base_url": settings.knowledge_api_base_url or None,
}
app.state.notify_provider = {
    "provider_name": _notify_tools.provider_name,
    "mode": _notify_tools.mode,
    "base_url": settings.notify_api_base_url or None,
}
app.state.providers = {
    "ecommerce": _ecommerce_tools,
    "ads": _ads_tools,
    "customer_service": _customer_service_tools,
    "knowledge": _knowledge_tools,
    "notify": _notify_tools,
}

_static_dir = Path(__file__).resolve().parent / "static"
if _static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(_static_dir)), name="static")


@app.get("/console")
def console() -> Response:
    if _static_dir.exists():
        return FileResponse(str(_static_dir / "console.html"))
    return Response(status_code=404)


@app.get(settings.metrics_path)
def metrics() -> Response:
    if not _metrics:
        return Response(status_code=404)
    return Response(content=_metrics.render_prometheus(), media_type="text/plain; version=0.0.4")


@app.get("/healthz")
def healthz() -> dict[str, object]:
    payload = {"status": "ok", "service": settings.app_name, "storage_backend": app.state.storage_backend}
    if app.state.storage_error:
        payload["storage_error"] = app.state.storage_error
    payload["queue_backend"] = app.state.queue_backend
    if app.state.queue_error:
        payload["queue_error"] = app.state.queue_error
    payload["ecommerce_provider"] = app.state.ecommerce_provider
    payload["ads_provider"] = app.state.ads_provider
    payload["customer_service_provider"] = app.state.customer_service_provider
    payload["knowledge_provider"] = app.state.knowledge_provider
    payload["notify_provider"] = app.state.notify_provider
    return payload


@app.on_event("startup")
def _start_execution_worker() -> None:
    if settings.execution_worker_enabled:
        app.state.execution_worker.start()


@app.on_event("shutdown")
def _stop_execution_worker() -> None:
    app.state.execution_worker.stop()


app.include_router(router)
