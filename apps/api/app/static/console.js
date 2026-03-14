const byId = (id) => document.getElementById(id);

const viewMap = {
  overview: {
    title: "概览",
    desc: "系统状态与快捷操作。",
  },
  tasks: {
    title: "任务",
    desc: "创建、执行与查看任务。",
  },
  approvals: {
    title: "审批",
    desc: "创建审批并提交决策。",
  },
  reports: {
    title: "报告",
    desc: "查询结构化报告结果。",
  },
  providers: {
    title: "工具健康",
    desc: "查看工具调用健康状态。",
  },
  settings: {
    title: "设置",
    desc: "API 地址与鉴权设置。",
  },
};

function setView(view) {
  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.view === view);
  });
  document.querySelectorAll(".view").forEach((section) => {
    section.classList.toggle("active", section.id === `view-${view}`);
  });
  byId("viewTitle").textContent = viewMap[view].title;
  byId("viewDesc").textContent = viewMap[view].desc;
}

function loadMeta() {
  byId("apiBase").value = localStorage.getItem("apiBase") || "";
  byId("apiKey").value = localStorage.getItem("apiKey") || "";
  byId("tenantId").value = localStorage.getItem("tenantId") || "";
  byId("jwtToken").value = localStorage.getItem("jwtToken") || "";
  byId("defaultActor").value = localStorage.getItem("defaultActor") || "operator";
}

function saveMeta() {
  localStorage.setItem("apiBase", byId("apiBase").value.trim());
  localStorage.setItem("apiKey", byId("apiKey").value.trim());
  localStorage.setItem("tenantId", byId("tenantId").value.trim());
  localStorage.setItem("jwtToken", byId("jwtToken").value.trim());
  localStorage.setItem("defaultActor", byId("defaultActor").value.trim());
}

function getHeaders() {
  saveMeta();
  const headers = { "Content-Type": "application/json" };
  const apiKey = byId("apiKey").value.trim();
  const tenantId = byId("tenantId").value.trim();
  const jwtToken = byId("jwtToken").value.trim();
  if (jwtToken) {
    headers["Authorization"] = `Bearer ${jwtToken}`;
  } else {
    if (apiKey) headers["X-API-Key"] = apiKey;
    if (tenantId) headers["X-Tenant-Id"] = tenantId;
  }
  return headers;
}

function getBaseUrl() {
  const value = byId("apiBase").value.trim();
  return value || window.location.origin;
}

async function request(path, options = {}) {
  const response = await fetch(`${getBaseUrl()}${path}`, options);
  const text = await response.text();
  try {
    return { status: response.status, data: JSON.parse(text) };
  } catch {
    return { status: response.status, data: text };
  }
}

function renderOutput(target, payload) {
  byId(target).textContent = JSON.stringify(payload, null, 2);
}

function clearContainer(id) {
  const el = byId(id);
  if (el) el.innerHTML = "";
}

function createPanel(title, meta = [], rows = [], list = []) {
  const panel = document.createElement("div");
  panel.className = "panel";

  const heading = document.createElement("h4");
  heading.textContent = title;
  panel.appendChild(heading);

  if (meta.length) {
    const metaEl = document.createElement("div");
    metaEl.className = "meta";
    meta.forEach((item) => {
      const pill = document.createElement("span");
      pill.textContent = item;
      metaEl.appendChild(pill);
    });
    panel.appendChild(metaEl);
  }

  if (rows.length) {
    const ul = document.createElement("ul");
    rows.forEach(([label, value]) => {
      const li = document.createElement("li");
      const key = document.createElement("span");
      key.textContent = label;
      const val = document.createElement("strong");
      val.textContent = value;
      li.appendChild(key);
      li.appendChild(val);
      ul.appendChild(li);
    });
    panel.appendChild(ul);
  }

  if (list.length) {
    const ul = document.createElement("ul");
    list.forEach((item) => {
      const li = document.createElement("li");
      li.textContent = item;
      ul.appendChild(li);
    });
    panel.appendChild(ul);
  }

  return panel;
}

function renderCreateTaskSummary(payload) {
  clearContainer("createTaskSummary");
  if (!payload || !payload.root_task) return;
  const container = byId("createTaskSummary");
  const root = payload.root_task;
  const plan = payload.plan || [];
  const children = payload.child_tasks || [];
  container.appendChild(
    createPanel(
      "根任务",
      [root.status, root.task_kind, root.priority],
      [
        ["任务ID", root.task_id],
        ["标题", root.title],
        ["租户", root.tenant_id],
        ["子任务数", String(children.length)],
      ]
    )
  );
  if (children.length) {
    const list = children.map((task) => `${task.plan_step}. ${task.assigned_agent} / ${task.status}`);
    container.appendChild(createPanel("子任务清单", [`步骤 ${plan.length || children.length}`], [], list));
  }
}

function renderTaskSummary(payload) {
  clearContainer("taskSummary");
  const container = byId("taskSummary");
  if (!payload) return;
  if (Array.isArray(payload)) {
    const list = payload.map((task) => `${task.task_id} / ${task.assigned_agent} / ${task.status}`);
    container.appendChild(createPanel("子任务列表", [`共 ${payload.length} 条`], [], list));
    return;
  }
  if (payload.task_id) {
    container.appendChild(
      createPanel(
        "任务信息",
        [payload.status, payload.task_kind, payload.priority],
        [
          ["任务ID", payload.task_id],
          ["标题", payload.title],
          ["Agent", payload.assigned_agent],
          ["租户", payload.tenant_id],
          ["父任务", payload.parent_task_id || "无"],
        ]
      )
    );
  }
}

function renderApprovalSummary(payload) {
  clearContainer("approvalSummary");
  const container = byId("approvalSummary");
  if (!payload) return;
  if (Array.isArray(payload)) {
    const list = payload.map((item) => `${item.action_type} / ${item.actor} / ${item.created_at}`);
    container.appendChild(createPanel("审批动作", [`共 ${payload.length} 条`], [], list));
    return;
  }
  if (payload.approval_id) {
    container.appendChild(
      createPanel(
        "审批信息",
        [payload.status],
        [
          ["审批单ID", payload.approval_id],
          ["任务ID", payload.task_id],
          ["申请人", payload.requested_by],
          ["审批人", payload.decided_by || "未审批"],
        ]
      )
    );
  }
}

function renderReportSummary(payload) {
  clearContainer("reportSummary");
  const container = byId("reportSummary");
  if (!payload || !payload.report) return;
  const report = payload.report;
  const list = (report.recommended_actions || []).map((item, index) => `${index + 1}. ${item}`);
  container.appendChild(
    createPanel(
      "报告摘要",
      [report.report_type],
      [
        ["摘要", report.summary || "-"],
        ["核心结论", report.executive_summary || "-"],
      ]
    )
  );
  if (list.length) {
    container.appendChild(createPanel("建议动作", [], [], list));
  }
}

function renderProvidersSummary(payload) {
  clearContainer("providersSummary");
  const container = byId("providersSummary");
  if (!payload || !payload.providers) return;
  Object.entries(payload.providers).forEach(([name, info]) => {
    const provider = info.provider || {};
    const status = info.status || "unknown";
    const meta = [status, provider.mode || "-", provider.provider_name || "-"];
    const rows = [];
    if (info.error) {
      rows.push(["错误", info.error.message || info.error.code || "unknown"]);
    }
    if (info.payload && info.payload.status) {
      rows.push(["探针", info.payload.status]);
    }
    container.appendChild(createPanel(name, meta, rows));
  });
}

function renderHealthMeta(payload) {
  const container = byId("healthMeta");
  container.innerHTML = "";
  if (!payload || typeof payload !== "object") return;

  const items = [
    ["存储模式", payload.storage_backend || "-"],
    ["队列模式", payload.queue_backend || "-"],
    ["存储错误", payload.storage_error || "无"],
    ["队列错误", payload.queue_error || "无"],
  ];

  const providers = [
    ["电商", payload.ecommerce_provider],
    ["广告", payload.ads_provider],
    ["客服", payload.customer_service_provider],
    ["知识库", payload.knowledge_provider],
    ["通知", payload.notify_provider],
  ];

  providers.forEach(([label, provider]) => {
    if (!provider) return;
    const name = provider.provider_name || "-";
    const mode = provider.mode || "-";
    const baseUrl = provider.base_url || "";
    const text = baseUrl ? `${name} / ${mode} / ${baseUrl}` : `${name} / ${mode}`;
    items.push([`${label} Provider`, text]);
  });

  items.forEach(([label, value]) => {
    const row = document.createElement("div");
    row.className = "kv-item";
    const key = document.createElement("span");
    key.textContent = label;
    const val = document.createElement("strong");
    val.textContent = value;
    row.appendChild(key);
    row.appendChild(val);
    container.appendChild(row);
  });
}

function defaultActor() {
  return byId("defaultActor").value.trim() || "operator";
}

async function createTask() {
  const payload = {
    tenant_id: byId("taskTenant").value.trim() || byId("tenantId").value.trim(),
    title: byId("taskTitle").value.trim(),
    goal: byId("taskGoal").value.trim(),
    input_payload: {
      shop_id: byId("taskShop").value.trim(),
      time_range: byId("taskRange").value.trim(),
    },
    approval_required: byId("taskApproval").checked,
  };
  const result = await request("/api/v1/tasks", {
    method: "POST",
    headers: getHeaders(),
    body: JSON.stringify(payload),
  });
  renderOutput("createTaskOutput", result);
  renderCreateTaskSummary(result.data);
  if (result.data && result.data.root_task) {
    byId("taskId").value = result.data.root_task.task_id;
    byId("approvalTaskId").value = result.data.root_task.task_id;
    byId("reportTaskId").value = result.data.root_task.task_id;
  }
}

async function fetchTask() {
  const taskId = byId("taskId").value.trim();
  const result = await request(`/api/v1/tasks/${taskId}`, { headers: getHeaders() });
  renderOutput("taskOutput", result);
  renderTaskSummary(result.data);
}

async function fetchChildren() {
  const taskId = byId("taskId").value.trim();
  const result = await request(`/api/v1/tasks/${taskId}/children`, { headers: getHeaders() });
  renderOutput("taskOutput", result);
  renderTaskSummary(result.data);
}

async function executeTask() {
  const taskId = byId("taskId").value.trim();
  const actor = byId("taskActor").value.trim() || defaultActor();
  const result = await request(`/api/v1/tasks/${taskId}/execute?actor=${encodeURIComponent(actor)}`, {
    method: "POST",
    headers: getHeaders(),
  });
  renderOutput("taskOutput", result);
  renderTaskSummary(result.data);
}

async function executePlan() {
  const taskId = byId("taskId").value.trim();
  const actor = byId("taskActor").value.trim() || defaultActor();
  const result = await request(`/api/v1/tasks/${taskId}/execute-plan?actor=${encodeURIComponent(actor)}`, {
    method: "POST",
    headers: getHeaders(),
  });
  renderOutput("taskOutput", result);
  renderTaskSummary(result.data);
}

async function fetchReport() {
  const taskId = byId("reportTaskId").value.trim();
  const result = await request(`/api/v1/tasks/${taskId}/report`, { headers: getHeaders() });
  renderOutput("reportOutput", result);
  renderReportSummary(result.data);
}

async function createApproval() {
  const payload = {
    task_id: byId("approvalTaskId").value.trim(),
    tenant_id: byId("approvalTenant").value.trim() || byId("tenantId").value.trim(),
    reason: byId("approvalReason").value.trim(),
    requested_by: byId("approvalRequester").value.trim(),
  };
  const result = await request("/api/v1/approvals", {
    method: "POST",
    headers: getHeaders(),
    body: JSON.stringify(payload),
  });
  renderOutput("approvalOutput", result);
  renderApprovalSummary(result.data);
  if (result.data && result.data.approval_id) {
    byId("approvalId").value = result.data.approval_id;
  }
}

async function decideApproval() {
  const approvalId = byId("approvalId").value.trim();
  const payload = {
    decided_by: byId("approvalDecider").value.trim(),
    approved: byId("approvalApproved").checked,
    comment: byId("approvalComment").value.trim(),
  };
  const result = await request(`/api/v1/approvals/${approvalId}/decision`, {
    method: "POST",
    headers: getHeaders(),
    body: JSON.stringify(payload),
  });
  renderOutput("approvalOutput", result);
  renderApprovalSummary(result.data);
}

async function fetchApproval() {
  const approvalId = byId("approvalId").value.trim();
  const result = await request(`/api/v1/approvals/${approvalId}`, { headers: getHeaders() });
  renderOutput("approvalOutput", result);
  renderApprovalSummary(result.data);
}

async function fetchApprovalActions() {
  const approvalId = byId("approvalId").value.trim();
  const result = await request(`/api/v1/approvals/${approvalId}/actions`, { headers: getHeaders() });
  renderOutput("approvalOutput", result);
  renderApprovalSummary(result.data);
}

async function fetchHealth() {
  const result = await request("/healthz");
  renderOutput("healthOutput", result);
  if (result.data && result.data.status) {
    byId("healthStatus").textContent = result.data.status;
  }
  if (result.data && result.data.storage_backend) {
    byId("healthStorage").textContent = result.data.storage_backend;
  }
  if (result.data && result.data.queue_backend) {
    byId("healthQueue").textContent = result.data.queue_backend;
  }
  renderHealthMeta(result.data);
}

function parseMetric(text, key) {
  const match = text.match(new RegExp(`${key}\\s+(\\d+(?:\\.\\d+)?)`));
  return match ? match[1] : "-";
}

async function fetchMetrics() {
  const result = await request("/metrics");
  renderOutput("metricsOutput", result);
  if (typeof result.data === "string") {
    byId("metricsRequests").textContent = parseMetric(result.data, "operator_hub_requests_total");
    byId("metricsErrors").textContent = parseMetric(result.data, "operator_hub_errors_total");
    byId("metricsSlow").textContent = parseMetric(result.data, "operator_hub_slow_requests_total");
  }
}

async function fetchProviders() {
  const result = await request("/api/v1/providers/health", { headers: getHeaders() });
  renderOutput("providersOutput", result);
  renderProvidersSummary(result.data);
}

document.addEventListener("DOMContentLoaded", () => {
  loadMeta();
  setView("overview");

  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.addEventListener("click", () => setView(btn.dataset.view));
  });

  byId("saveSettingsBtn").addEventListener("click", saveMeta);
  byId("refreshOverview").addEventListener("click", () => {
    fetchHealth();
    fetchMetrics();
  });

  byId("createTaskBtn").addEventListener("click", createTask);
  byId("fetchTaskBtn").addEventListener("click", fetchTask);
  byId("fetchChildrenBtn").addEventListener("click", fetchChildren);
  byId("executeTaskBtn").addEventListener("click", executeTask);
  byId("executePlanBtn").addEventListener("click", executePlan);

  byId("createApprovalBtn").addEventListener("click", createApproval);
  byId("decideApprovalBtn").addEventListener("click", decideApproval);
  byId("fetchApprovalBtn").addEventListener("click", fetchApproval);
  byId("fetchApprovalActionsBtn").addEventListener("click", fetchApprovalActions);

  byId("fetchReportBtn").addEventListener("click", fetchReport);
  byId("fetchProvidersBtn").addEventListener("click", fetchProviders);

  fetchHealth();
  fetchMetrics();
});
