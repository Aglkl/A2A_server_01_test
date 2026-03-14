# Operator_Hub

Operator_Hub 是一个面向电商运营场景的 A2A + MCP 运营中台项目。本仓库当前落地的是一期最小可运行后端骨架，重点覆盖任务中心、父子任务执行计划、任务事件、审批骨架和健康检查，为后续接入真实 Agent、MCP Server 和前端控制台打底。

## 当前能力

- FastAPI 后端基础服务
- 根任务创建与父子任务自动拆分
- 统一任务状态机与事件流
- 简化版审批申请与审批决策接口
- Agent 注册表与本地执行器
- 已接入 `data_agent`、`product_ops_agent`、`marketing_agent`、`service_qc_agent`、`content_agent`、`report_agent`
- 已补电商、广告、客服、知识库、通知 MCP 示例服务
- MySQL 初始化脚本
- 本地内存仓储，便于无数据库时开发和测试

## 目录结构

```text
operator_hub/
├── apps/api/app
│   ├── api/routes.py
│   ├── core/config.py
│   ├── repositories/in_memory.py
│   ├── schemas/
│   └── services/
├── apps/api/tests
├── infra/mysql/init/001_operator_hub.sql
├── pyproject.toml
└── README.md
```

## 启动方式

```bash
cd D:\Operator_Hub\operator_hub
python -m pip install -e .[dev]
uvicorn app.main:app --app-dir apps/api --reload
```

访问 `http://127.0.0.1:8000/docs` 查看接口文档。

服务启动时会自动读取项目根目录的 `.env` 文件（可用 `ENV_FILE` 指定路径）。

### 独立 Worker

执行网关建议以独立 worker 进程运行，避免与 API 进程耦合：

```bash
cd D:\Operator_Hub\operator_hub
python -B scripts/run_worker.py
```

Windows PowerShell 示例：

```powershell
.\scripts\run_worker.ps1
```

仅执行一次队列调度后退出：

```bash
python -B scripts/run_worker.py --once
```

## 控制台

提供最小可用控制台：`GET /console`。支持创建任务、执行计划、审批流与报告查询。

## 访问鉴权

如需开启接口鉴权，可在 `.env` 中配置：

- `AUTH_ENABLED=true`
- `AUTH_HEADER=X-API-Key`（可自定义）
- `AUTH_API_KEYS=key1,key2`（逗号分隔）
- `AUTH_ALLOWLIST_PATHS=/healthz,/metrics,/docs,/openapi.json,/redoc`

启用后，非白名单路径必须携带指定 Header 且值在 `AUTH_API_KEYS` 中。

多租户鉴权可配置 `AUTH_TENANT_HEADER` 与 `AUTH_TENANT_KEYS`，示例：

```
AUTH_TENANT_HEADER=X-Tenant-Id
AUTH_TENANT_KEYS=key1:tenant_a|tenant_b,key2:tenant_c
```

启用后会校验请求头中的租户是否在 key 对应的允许列表中。

JWT 鉴权可配置：

- `AUTH_JWT_ENABLED=true`
- `AUTH_JWT_SECRET=your-secret`
- `AUTH_JWT_ALG=HS256`
- `AUTH_JWT_ISSUER`、`AUTH_JWT_AUDIENCE`（可选）
- `AUTH_JWT_TENANT_CLAIM=tenant_id`

启用后请求需携带 `Authorization: Bearer <token>`，系统将从 token 中解析租户并用于权限校验。

## 审计日志

可通过 `AUDIT_LOG_ENABLED` 与 `AUDIT_LOG_PATH` 配置审计日志写入（默认 `audit.log`，按 JSON 行写入）。
如需外部审计汇聚，可配置 `AUDIT_LOG_WEBHOOK_URL`。

## 监控与告警

项目提供 Prometheus 抓取与告警规则示例，位于 `infra/monitoring`：

- `prometheus.yml`：Prometheus 抓取配置
- `alert_rules.yml`：告警规则

默认抓取目标为 `host.docker.internal:8000`（Windows Docker 环境），如需调整请修改 targets。

## LLM 配置

本项目通过配置文件读取 LLM 信息，默认读取项目根目录下的 `llm_config.json`。可参考 `llm_config.example.json`：

```json
{
  "enabled": true,
  "provider": "volcengine_ark",
  "api_key": "YOUR_API_KEY",
  "base_url": "https://operator.las.cn-beijing.volces.com/api/v1",
  "model": "doubao-seed-1-6-251015",
  "timeout": 30,
  "temperature": 0.3,
  "max_tokens": 1024
}
```

如需临时关闭 LLM，可把 `enabled` 设为 `false` 或设置环境变量 `LLM_ENABLED=false`。如需修改配置文件路径，可在环境变量中设置 `LLM_CONFIG_PATH`。

## 存储模式

当前支持三种持久化模式：

- `STORAGE_BACKEND=inmemory`
  纯内存模式，适合本地开发与快速联调
- `STORAGE_BACKEND=mysql`
  强制使用 MySQL，初始化失败会直接报错
- `STORAGE_BACKEND=auto`
  优先尝试 MySQL，连接失败时自动回退到内存模式

健康检查接口会返回当前实际启用的 `storage_backend`。

## 电商平台 Provider 模式

当前 `mcp_ecommerce_platform` 和 `data_agent` 共用同一套电商平台适配层，支持四种 Provider：

- `ECOMMERCE_PROVIDER=mock`
  使用项目内置假数据，适合本地开发和演示
- `ECOMMERCE_PROVIDER=http`
  通过 HTTP 调用真实电商平台或企业内部运营中台 API
- `ECOMMERCE_PROVIDER=fakestore`
  接入 FakeStoreAPI（`docs-data.json`），使用 `/products` 与 `/carts` 合成店铺快照与商品指标
- `ECOMMERCE_PROVIDER=auto`
  若配置了 `ECOMMERCE_API_BASE_URL`，则自动启用 HTTP Provider，否则回退为 Mock

真实 HTTP Provider 约定以下接口：

- `GET {ECOMMERCE_SHOP_SNAPSHOT_PATH}?shop_id=xxx&time_range=7d`
- `GET {ECOMMERCE_PRODUCT_METRICS_PATH}?shop_id=xxx&time_range=7d`
- `GET {ECOMMERCE_REVIEWS_PATH}?shop_id=xxx&limit=5`

接口既支持直接返回数组/对象，也支持包装成 `{ "data": ... }` 的格式。
支持可选签名字段，默认 `ECOMMERCE_SIGNING_SCHEME=none`。如需 HMAC 签名，请配置 `ECOMMERCE_SIGNING_SCHEME=hmac_sha256` 或 `hmac_sha256_ts`，并设置 `ECOMMERCE_SIGNING_KEY`、`ECOMMERCE_SIGNING_SECRET`。

FakeStore Provider 使用的接口：

- `GET {ECOMMERCE_FAKESTORE_PRODUCTS_PATH}`（默认 `/products`）
- `GET {ECOMMERCE_FAKESTORE_CARTS_PATH}`（默认 `/carts`）
- `POST {ECOMMERCE_FAKESTORE_AUTH_PATH}`（默认 `/auth/login`，可选）

FakeStore 不提供店铺/评价接口，因此系统会根据商品与购物车数据生成：

- 店铺快照（GMV、订单数、类目 Top）
- 商品指标（点击/转化/退款/库存天数为规则估算）
- 评价样本（规则生成，保证包含负向样本）

常用配置：

- `ECOMMERCE_FAKESTORE_BASE_URL=https://fakestoreapi.com`
- `ECOMMERCE_FAKESTORE_USERNAME` / `ECOMMERCE_FAKESTORE_PASSWORD`（可选，用于登录取 token）

## 广告平台 Provider 模式

广告平台与电商平台一致，也支持 `mock/http/auto` 三种 Provider，配置项以 `ADS_` 开头。

真实 HTTP Provider 约定以下接口：

- `GET {ADS_SNAPSHOT_PATH}?shop_id=xxx&time_range=7d`
- `GET {ADS_CAMPAIGNS_PATH}?shop_id=xxx&time_range=7d`
支持可选签名字段，默认 `ADS_SIGNING_SCHEME=none`。如需 HMAC 签名，请配置 `ADS_SIGNING_SCHEME=hmac_sha256`、`ADS_SIGNING_KEY`、`ADS_SIGNING_SECRET`。

## 客服平台 Provider 模式

客服平台与电商平台一致，也支持 `mock/http/auto` 三种 Provider，配置项以 `CUSTOMER_SERVICE_` 开头。

真实 HTTP Provider 约定以下接口：

- `GET {CUSTOMER_SERVICE_SESSIONS_PATH}?shop_id=xxx&time_range=7d&limit=5`
- `GET {CUSTOMER_SERVICE_AFTER_SALES_PATH}?shop_id=xxx&time_range=7d`

接口既支持直接返回数组，也支持包装成 `{ "data": ... }` 或 `{ "items": ... }` 的格式。
支持可选签名字段，默认 `CUSTOMER_SERVICE_SIGNING_SCHEME=none`。如需 HMAC 签名，请配置 `CUSTOMER_SERVICE_SIGNING_SCHEME=hmac_sha256` 或 `hmac_sha256_ts`，并设置 `CUSTOMER_SERVICE_SIGNING_KEY`、`CUSTOMER_SERVICE_SIGNING_SECRET`。

## 知识库 Provider 模式

知识库与电商平台一致，也支持 `mock/http/local/auto` 四种 Provider，配置项以 `KNOWLEDGE_` 开头。

真实 HTTP Provider 约定以下接口：

- `GET {KNOWLEDGE_SEARCH_PATH}?query=xxx&limit=3`

接口既支持直接返回数组，也支持包装成 `{ "data": ... }` 或 `{ "items": ... }` 的格式。
支持可选签名字段，默认 `KNOWLEDGE_SIGNING_SCHEME=none`。如需 HMAC 签名，请配置 `KNOWLEDGE_SIGNING_SCHEME=hmac_sha256` 或 `hmac_sha256_ts`，并设置 `KNOWLEDGE_SIGNING_KEY`、`KNOWLEDGE_SIGNING_SECRET`。

本地知识库模式：

- `KNOWLEDGE_PROVIDER=local`
- `KNOWLEDGE_LOCAL_PATH=knowledge_base`（默认项目根目录下的 `knowledge_base`）
- `KNOWLEDGE_LOCAL_GLOB=**/*.md`

本地模式会读取 Markdown 文档，按关键词进行简单匹配并返回片段，适合快速落地内部知识库。
支持在 Markdown 顶部使用简易 Frontmatter（`---`）定义 `title` 和 `tags`，并可在检索时用 `tag:xxx` 过滤。

## 通知 Provider 模式

通知平台也支持 `mock/http/auto` 三种 Provider，配置项以 `NOTIFY_` 开头。

真实 HTTP Provider 约定以下接口：

- `POST {NOTIFY_SEND_PATH}`，请求体示例：
  `{ "channel": "email", "title": "daily_report", "content": "xxx", "receivers": ["ops@example.com"] }`

接口支持直接返回对象，也支持包装成 `{ "data": ... }` 的格式。
支持可选签名字段，默认 `NOTIFY_SIGNING_SCHEME=none`。如需 HMAC 签名，请配置 `NOTIFY_SIGNING_SCHEME=hmac_sha256` 或 `hmac_sha256_ts`，并设置 `NOTIFY_SIGNING_KEY`、`NOTIFY_SIGNING_SECRET`。

可选配置通道专用路径（若配置则按通道路由）：

- `NOTIFY_EMAIL_PATH`
- `NOTIFY_FEISHU_PATH`
- `NOTIFY_WECOM_PATH`
- `NOTIFY_WEBHOOK_PATH`

飞书接入支持两种方式：

1. 通过 `NOTIFY_FEISHU_PATH` 走统一通知平台转发。
2. 直接配置飞书机器人 Webhook：`NOTIFY_FEISHU_WEBHOOK_URL`，如机器人开启签名则配置 `NOTIFY_FEISHU_WEBHOOK_SECRET`。

飞书 Webhook 发送格式为 `msg_type=text`，`content.text` 包含标题与正文；开启签名时需包含 `timestamp` 与 `sign` 字段。

## Provider 健康探针与重试

平台 HTTP Provider 内置重试与限流退避，可通过以下环境变量统一调整：

- `API_MAX_RETRIES`：最大重试次数
- `API_RETRY_BACKOFF`：退避起始秒数
- `API_RETRY_BACKOFF_MAX`：最大退避秒数
- `API_RETRY_STATUSES`：触发重试的 HTTP 状态码列表

每个 Provider 支持 `*_HEALTH_PATH` 配置健康探针路径，新增接口：

- `GET /api/v1/providers/health`：返回各 Provider 探针结果

## 执行器并发与失败策略

执行计划支持基础并发与失败策略配置：

- `EXECUTION_MAX_CONCURRENCY`：执行器并发数（默认 1）
- `EXECUTION_MAX_RETRIES`：单任务最大重试次数（默认 0）
- `EXECUTION_RETRY_BACKOFF`：重试退避起始秒数
- `EXECUTION_RETRY_BACKOFF_MAX`：最大退避秒数
- `EXECUTION_FAIL_FAST`：子任务失败时是否快速失败（默认 true）

## 执行网关与生产级队列

执行网关负责把根任务拆分后的子任务推入执行队列，并由工作器并发消费。该模式适合生产部署下的异步执行与失败补偿。

启用方式：

- `EXECUTION_GATEWAY_ENABLED=true`
- `EXECUTION_QUEUE_BACKEND=auto`（建议与存储一致）
- `EXECUTION_WORKER_ENABLED=true`

常用配置：

- `EXECUTION_QUEUE_MAX_ATTEMPTS`：队列最大重试次数
- `EXECUTION_QUEUE_LEASE_SECONDS`：任务租约秒数（避免多 worker 重复消费）
- `EXECUTION_QUEUE_POLL_INTERVAL`：空轮询间隔
- `EXECUTION_WORKER_CONCURRENCY`：worker 并发数
- `EXECUTION_COMPENSATION_ENABLED`：失败补偿开关
- `EXECUTION_COMPENSATION_CANCEL_PENDING`：失败时取消未执行子任务

网关接口：

- `POST /api/v1/tasks/{task_id}/enqueue`：将根任务子任务入队
- `POST /api/v1/execution/dispatch`：手动触发一次队列消费（调试用）
- `GET /api/v1/execution/queue/{parent_task_id}`：查看父任务队列项

补偿策略默认会在失败时取消同父任务的待执行子任务，并记录补偿产物。若需要平台级回滚，可在补偿阶段接入专用回滚 Agent。

## 通知渠道配置

通知默认走 `NOTIFY_DEFAULT_CHANNEL`，失败时可回退到 `NOTIFY_FALLBACK_CHANNEL`。默认接收人可通过 `NOTIFY_DEFAULT_RECEIVERS`（逗号分隔）配置。

## 一期接口

- `GET /healthz`：健康检查
- `GET /api/v1/providers/health`：Provider 探针结果
- `GET /metrics`：基础指标（Prometheus 格式）
- `GET /console`：运营控制台（静态页面）
- `POST /api/v1/tasks`：创建根任务并自动生成子任务
- `GET /api/v1/tasks/{task_id}`：查看任务详情
- `GET /api/v1/tasks/{task_id}/children`：查看子任务
- `GET /api/v1/tasks/{task_id}/events`：查看任务事件
- `GET /api/v1/tasks/{task_id}/report`：获取报告结果
- `POST /api/v1/tasks/{task_id}/status`：推进任务状态
- `POST /api/v1/tasks/{task_id}/execute`：执行已接入的本地 Agent
- `POST /api/v1/tasks/{task_id}/execute-plan`：执行根任务计划并汇总报告
- `POST /api/v1/tasks/{task_id}/enqueue`：执行网关入队
- `POST /api/v1/execution/dispatch`：手动触发队列消费
- `GET /api/v1/execution/queue/{parent_task_id}`：查看队列任务
- `POST /api/v1/approvals`：创建审批单
- `GET /api/v1/approvals/{approval_id}`：查看审批单
- `POST /api/v1/approvals/{approval_id}/decision`：审批通过或拒绝
- `GET /api/v1/approvals/{approval_id}/actions`：查看审批动作记录
- `GET /api/v1/agents`：查看 Agent 注册表

## MCP 示例服务

已新增以下 MCP 示例服务：

```bash
uvicorn server:app --app-dir mcp_servers/ecommerce --reload --port 8100
uvicorn server:app --app-dir mcp_servers/ads --reload --port 8101
uvicorn server:app --app-dir mcp_servers/customer_service --reload --port 8102
uvicorn server:app --app-dir mcp_servers/knowledge --reload --port 8103
uvicorn server:app --app-dir mcp_servers/notify --reload --port 8104
```

各服务提供的示例接口：

- `GET /healthz`
- `GET /tools/query_shop_snapshot` (ecommerce)
- `GET /tools/query_product_metrics` (ecommerce)
- `GET /tools/query_reviews` (ecommerce)
- `GET /tools/query_ads_snapshot` (ads)
- `GET /tools/query_campaign_performance` (ads)
- `GET /tools/query_sessions` (customer_service)
- `GET /tools/query_after_sales` (customer_service)
- `GET /tools/search_documents` (knowledge)
- `POST /tools/send_notification` (notify)

当对应 Provider 为 `http` 且配置了 `*_API_BASE_URL` 时，这些服务会作为“真实平台 API 代理层”运行；当未配置真实 API 时，则自动回退为本地 Mock 数据。

## 下一阶段

- 接入 Redis 与执行器
- 抽象真实 A2A Agent 注册与调度
- 为电商、广告、客服、知识库等能力落地 MCP Server
- 增加前端控制台与审计查询
- 为 `product_ops_agent`、`marketing_agent` 等 Agent 增加真实执行器
