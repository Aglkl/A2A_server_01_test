CREATE DATABASE IF NOT EXISTS operator_hub DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE operator_hub;

CREATE TABLE IF NOT EXISTS agent_tasks (
  task_id VARCHAR(64) PRIMARY KEY,
  parent_task_id VARCHAR(64) NULL,
  tenant_id VARCHAR(64) NOT NULL,
  title VARCHAR(255) NOT NULL,
  goal TEXT NOT NULL,
  assigned_agent VARCHAR(64) NOT NULL,
  task_kind VARCHAR(32) NOT NULL,
  status VARCHAR(32) NOT NULL,
  priority VARCHAR(16) NOT NULL,
  approval_required TINYINT(1) NOT NULL DEFAULT 0,
  plan_step INT NOT NULL DEFAULT 1,
  depends_on_task_ids JSON NULL,
  input_payload JSON NULL,
  artifacts JSON NULL,
  created_at DATETIME NOT NULL,
  updated_at DATETIME NOT NULL,
  INDEX idx_agent_tasks_parent (parent_task_id),
  INDEX idx_agent_tasks_tenant_status (tenant_id, status)
);

CREATE TABLE IF NOT EXISTS agent_task_events (
  event_id VARCHAR(64) PRIMARY KEY,
  task_id VARCHAR(64) NOT NULL,
  event_type VARCHAR(64) NOT NULL,
  from_status VARCHAR(32) NULL,
  to_status VARCHAR(32) NULL,
  payload JSON NULL,
  created_at DATETIME NOT NULL,
  INDEX idx_agent_task_events_task (task_id, created_at)
);

CREATE TABLE IF NOT EXISTS approval_records (
  approval_id VARCHAR(64) PRIMARY KEY,
  task_id VARCHAR(64) NOT NULL,
  tenant_id VARCHAR(64) NOT NULL,
  status VARCHAR(32) NOT NULL,
  reason TEXT NOT NULL,
  requested_by VARCHAR(64) NOT NULL,
  decided_by VARCHAR(64) NULL,
  decision_comment TEXT NULL,
  created_at DATETIME NOT NULL,
  updated_at DATETIME NOT NULL,
  INDEX idx_approval_records_task (task_id)
);

CREATE TABLE IF NOT EXISTS approval_actions (
  action_id VARCHAR(64) PRIMARY KEY,
  approval_id VARCHAR(64) NOT NULL,
  action_type VARCHAR(32) NOT NULL,
  actor VARCHAR(64) NOT NULL,
  comment_text TEXT NULL,
  created_at DATETIME NOT NULL,
  INDEX idx_approval_actions_approval (approval_id, created_at)
);

CREATE TABLE IF NOT EXISTS agent_task_queue (
  queue_id VARCHAR(64) PRIMARY KEY,
  task_id VARCHAR(64) NOT NULL,
  parent_task_id VARCHAR(64) NULL,
  tenant_id VARCHAR(64) NOT NULL,
  status VARCHAR(32) NOT NULL,
  priority VARCHAR(16) NOT NULL,
  scheduled_at DATETIME NOT NULL,
  locked_by VARCHAR(64) NULL,
  locked_until DATETIME NULL,
  attempts INT NOT NULL DEFAULT 0,
  max_attempts INT NOT NULL DEFAULT 0,
  last_error TEXT NULL,
  created_at DATETIME NOT NULL,
  updated_at DATETIME NOT NULL,
  INDEX idx_agent_task_queue_status (status, scheduled_at),
  INDEX idx_agent_task_queue_parent (parent_task_id),
  INDEX idx_agent_task_queue_task (task_id)
);
