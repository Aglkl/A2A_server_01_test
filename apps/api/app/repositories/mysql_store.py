from __future__ import annotations

import json
from datetime import datetime

from app.core.database import MySQLDatabase
from app.schemas.approvals import ApprovalActionRecord, ApprovalRecord
from app.schemas.events import TaskEventRecord
from app.schemas.queue import QueueItem, QueueStatus
from app.schemas.tasks import TaskKind, TaskPriority, TaskRecord, TaskStatus


def _to_mysql_datetime(value: datetime) -> datetime:
    return value.replace(tzinfo=None) if value.tzinfo else value


class MySQLTaskStore:
    def __init__(self, db: MySQLDatabase) -> None:
        self.db = db

    def save(self, task: TaskRecord) -> TaskRecord:
        conn = self.db.connect()
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO agent_tasks (
                    task_id, parent_task_id, tenant_id, title, goal, assigned_agent, task_kind,
                    status, priority, approval_required, plan_step, depends_on_task_ids,
                    input_payload, artifacts, created_at, updated_at
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s,
                    %s, %s, %s, %s
                )
                ON DUPLICATE KEY UPDATE
                    parent_task_id = VALUES(parent_task_id),
                    tenant_id = VALUES(tenant_id),
                    title = VALUES(title),
                    goal = VALUES(goal),
                    assigned_agent = VALUES(assigned_agent),
                    task_kind = VALUES(task_kind),
                    status = VALUES(status),
                    priority = VALUES(priority),
                    approval_required = VALUES(approval_required),
                    plan_step = VALUES(plan_step),
                    depends_on_task_ids = VALUES(depends_on_task_ids),
                    input_payload = VALUES(input_payload),
                    artifacts = VALUES(artifacts),
                    updated_at = VALUES(updated_at)
                """,
                (
                    task.task_id,
                    task.parent_task_id,
                    task.tenant_id,
                    task.title,
                    task.goal,
                    task.assigned_agent,
                    task.task_kind.value,
                    task.status.value,
                    task.priority.value,
                    int(task.approval_required),
                    task.plan_step,
                    self.db.json_dumps(task.depends_on_task_ids),
                    self.db.json_dumps(task.input_payload),
                    self.db.json_dumps(task.artifacts),
                    _to_mysql_datetime(task.created_at),
                    _to_mysql_datetime(task.updated_at),
                ),
            )
            conn.commit()
            cursor.close()
            return task
        finally:
            conn.close()

    def get(self, task_id: str) -> TaskRecord | None:
        conn = self.db.connect()
        try:
            cursor = conn.cursor(dictionary=True)
            cursor.execute("SELECT * FROM agent_tasks WHERE task_id = %s", (task_id,))
            row = cursor.fetchone()
            cursor.close()
            return self._row_to_task(row) if row else None
        finally:
            conn.close()

    def list_by_parent_task_id(self, parent_task_id: str) -> list[TaskRecord]:
        conn = self.db.connect()
        try:
            cursor = conn.cursor(dictionary=True)
            cursor.execute(
                "SELECT * FROM agent_tasks WHERE parent_task_id = %s ORDER BY plan_step ASC, created_at ASC",
                (parent_task_id,),
            )
            rows = cursor.fetchall()
            cursor.close()
            return [self._row_to_task(row) for row in rows]
        finally:
            conn.close()

    def _row_to_task(self, row: dict) -> TaskRecord:
        return TaskRecord(
            task_id=row["task_id"],
            parent_task_id=row["parent_task_id"],
            tenant_id=row["tenant_id"],
            title=row["title"],
            goal=row["goal"],
            assigned_agent=row["assigned_agent"],
            task_kind=TaskKind(row["task_kind"]),
            status=TaskStatus(row["status"]),
            priority=TaskPriority(row["priority"]),
            approval_required=bool(row["approval_required"]),
            plan_step=row["plan_step"],
            depends_on_task_ids=json.loads(row["depends_on_task_ids"] or "[]"),
            input_payload=json.loads(row["input_payload"] or "{}"),
            artifacts=json.loads(row["artifacts"] or "[]"),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )


class MySQLEventStore:
    def __init__(self, db: MySQLDatabase) -> None:
        self.db = db

    def add(self, event: TaskEventRecord) -> TaskEventRecord:
        conn = self.db.connect()
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO agent_task_events (event_id, task_id, event_type, from_status, to_status, payload, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE
                    event_type = VALUES(event_type),
                    from_status = VALUES(from_status),
                    to_status = VALUES(to_status),
                    payload = VALUES(payload)
                """,
                (
                    event.event_id,
                    event.task_id,
                    event.event_type,
                    event.from_status,
                    event.to_status,
                    self.db.json_dumps(event.payload),
                    _to_mysql_datetime(event.created_at),
                ),
            )
            conn.commit()
            cursor.close()
            return event
        finally:
            conn.close()

    def list_by_task_id(self, task_id: str) -> list[TaskEventRecord]:
        conn = self.db.connect()
        try:
            cursor = conn.cursor(dictionary=True)
            cursor.execute(
                "SELECT * FROM agent_task_events WHERE task_id = %s ORDER BY created_at ASC",
                (task_id,),
            )
            rows = cursor.fetchall()
            cursor.close()
            return [
                TaskEventRecord(
                    event_id=row["event_id"],
                    task_id=row["task_id"],
                    event_type=row["event_type"],
                    from_status=row["from_status"],
                    to_status=row["to_status"],
                    payload=json.loads(row["payload"] or "{}"),
                    created_at=row["created_at"],
                )
                for row in rows
            ]
        finally:
            conn.close()


class MySQLApprovalStore:
    def __init__(self, db: MySQLDatabase) -> None:
        self.db = db

    def save(self, record: ApprovalRecord) -> ApprovalRecord:
        conn = self.db.connect()
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO approval_records (
                    approval_id, task_id, tenant_id, status, reason, requested_by,
                    decided_by, decision_comment, created_at, updated_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE
                    task_id = VALUES(task_id),
                    tenant_id = VALUES(tenant_id),
                    status = VALUES(status),
                    reason = VALUES(reason),
                    requested_by = VALUES(requested_by),
                    decided_by = VALUES(decided_by),
                    decision_comment = VALUES(decision_comment),
                    updated_at = VALUES(updated_at)
                """,
                (
                    record.approval_id,
                    record.task_id,
                    record.tenant_id,
                    record.status.value,
                    record.reason,
                    record.requested_by,
                    record.decided_by,
                    record.decision_comment,
                    _to_mysql_datetime(record.created_at),
                    _to_mysql_datetime(record.updated_at),
                ),
            )
            conn.commit()
            cursor.close()
            return record
        finally:
            conn.close()

    def get(self, approval_id: str) -> ApprovalRecord | None:
        conn = self.db.connect()
        try:
            cursor = conn.cursor(dictionary=True)
            cursor.execute("SELECT * FROM approval_records WHERE approval_id = %s", (approval_id,))
            row = cursor.fetchone()
            cursor.close()
            if not row:
                return None
            return ApprovalRecord(
                approval_id=row["approval_id"],
                task_id=row["task_id"],
                tenant_id=row["tenant_id"],
                status=row["status"],
                reason=row["reason"],
                requested_by=row["requested_by"],
                decided_by=row["decided_by"],
                decision_comment=row["decision_comment"],
                created_at=row["created_at"],
                updated_at=row["updated_at"],
            )
        finally:
            conn.close()

    def add_action(self, action: ApprovalActionRecord) -> ApprovalActionRecord:
        conn = self.db.connect()
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO approval_actions (action_id, approval_id, action_type, actor, comment_text, created_at)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE
                    action_type = VALUES(action_type),
                    actor = VALUES(actor),
                    comment_text = VALUES(comment_text)
                """,
                (
                    action.action_id,
                    action.approval_id,
                    action.action_type,
                    action.actor,
                    action.comment_text,
                    _to_mysql_datetime(action.created_at),
                ),
            )
            conn.commit()
            cursor.close()
            return action
        finally:
            conn.close()

    def list_actions(self, approval_id: str) -> list[ApprovalActionRecord]:
        conn = self.db.connect()
        try:
            cursor = conn.cursor(dictionary=True)
            cursor.execute(
                "SELECT * FROM approval_actions WHERE approval_id = %s ORDER BY created_at ASC",
                (approval_id,),
            )
            rows = cursor.fetchall()
            cursor.close()
            return [
                ApprovalActionRecord(
                    action_id=row["action_id"],
                    approval_id=row["approval_id"],
                    action_type=row["action_type"],
                    actor=row["actor"],
                    comment_text=row["comment_text"],
                    created_at=row["created_at"],
                )
                for row in rows
            ]
        finally:
            conn.close()


class MySQLQueueStore:
    def __init__(self, db: MySQLDatabase) -> None:
        self.db = db

    def enqueue(self, item: QueueItem) -> QueueItem:
        return self.save(item)

    def save(self, item: QueueItem) -> QueueItem:
        conn = self.db.connect()
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO agent_task_queue (
                    queue_id, task_id, parent_task_id, tenant_id, status, priority,
                    scheduled_at, locked_by, locked_until, attempts, max_attempts,
                    last_error, created_at, updated_at
                ) VALUES (
                    %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s,
                    %s, %s, %s
                )
                ON DUPLICATE KEY UPDATE
                    status = VALUES(status),
                    priority = VALUES(priority),
                    scheduled_at = VALUES(scheduled_at),
                    locked_by = VALUES(locked_by),
                    locked_until = VALUES(locked_until),
                    attempts = VALUES(attempts),
                    max_attempts = VALUES(max_attempts),
                    last_error = VALUES(last_error),
                    updated_at = VALUES(updated_at)
                """,
                (
                    item.queue_id,
                    item.task_id,
                    item.parent_task_id,
                    item.tenant_id,
                    item.status.value,
                    item.priority,
                    _to_mysql_datetime(item.scheduled_at),
                    item.locked_by,
                    _to_mysql_datetime(item.locked_until) if item.locked_until else None,
                    item.attempts,
                    item.max_attempts,
                    item.last_error,
                    _to_mysql_datetime(item.created_at),
                    _to_mysql_datetime(item.updated_at),
                ),
            )
            conn.commit()
            cursor.close()
            return item
        finally:
            conn.close()

    def get(self, queue_id: str) -> QueueItem | None:
        conn = self.db.connect()
        try:
            cursor = conn.cursor(dictionary=True)
            cursor.execute("SELECT * FROM agent_task_queue WHERE queue_id = %s", (queue_id,))
            row = cursor.fetchone()
            cursor.close()
            return self._row_to_item(row) if row else None
        finally:
            conn.close()

    def list_by_parent_task_id(self, parent_task_id: str) -> list[QueueItem]:
        conn = self.db.connect()
        try:
            cursor = conn.cursor(dictionary=True)
            cursor.execute(
                "SELECT * FROM agent_task_queue WHERE parent_task_id = %s ORDER BY scheduled_at ASC, created_at ASC",
                (parent_task_id,),
            )
            rows = cursor.fetchall()
            cursor.close()
            return [self._row_to_item(row) for row in rows]
        finally:
            conn.close()

    def lease(self, worker_id: str, limit: int, lease_seconds: int) -> list[QueueItem]:
        conn = self.db.connect()
        try:
            cursor = conn.cursor(dictionary=True)
            cursor.execute("START TRANSACTION")
            cursor.execute(
                """
                SELECT * FROM agent_task_queue
                WHERE status = %s
                  AND scheduled_at <= NOW()
                  AND (locked_until IS NULL OR locked_until <= NOW())
                ORDER BY scheduled_at ASC, created_at ASC
                LIMIT %s
                FOR UPDATE SKIP LOCKED
                """,
                (QueueStatus.pending.value, limit),
            )
            rows = cursor.fetchall()
            if not rows:
                cursor.execute("COMMIT")
                cursor.close()
                return []
            queue_ids = [row["queue_id"] for row in rows]
            cursor.execute(
                """
                UPDATE agent_task_queue
                SET status = %s,
                    locked_by = %s,
                    locked_until = DATE_ADD(NOW(), INTERVAL %s SECOND),
                    attempts = attempts + 1,
                    updated_at = NOW()
                WHERE queue_id IN (%s)
                """
                % ("%s", "%s", "%s", ",".join(["%s"] * len(queue_ids))),
                [QueueStatus.leased.value, worker_id, lease_seconds, *queue_ids],
            )
            cursor.execute(
                "SELECT * FROM agent_task_queue WHERE queue_id IN (%s)" % ",".join(["%s"] * len(queue_ids)),
                queue_ids,
            )
            updated_rows = cursor.fetchall()
            cursor.execute("COMMIT")
            cursor.close()
            return [self._row_to_item(row) for row in updated_rows]
        finally:
            conn.close()

    def cancel_by_parent_task_id(self, parent_task_id: str, reason: str) -> int:
        conn = self.db.connect()
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                UPDATE agent_task_queue
                SET status = %s,
                    last_error = %s,
                    locked_by = NULL,
                    locked_until = NULL,
                    updated_at = NOW()
                WHERE parent_task_id = %s
                  AND status NOT IN (%s, %s, %s)
                """,
                (
                    QueueStatus.cancelled.value,
                    reason,
                    parent_task_id,
                    QueueStatus.completed.value,
                    QueueStatus.failed.value,
                    QueueStatus.cancelled.value,
                ),
            )
            conn.commit()
            cursor.close()
            return cursor.rowcount
        finally:
            conn.close()

    def _row_to_item(self, row: dict) -> QueueItem:
        return QueueItem(
            queue_id=row["queue_id"],
            task_id=row["task_id"],
            parent_task_id=row["parent_task_id"],
            tenant_id=row["tenant_id"],
            status=QueueStatus(row["status"]),
            priority=row["priority"],
            scheduled_at=row["scheduled_at"],
            locked_by=row.get("locked_by"),
            locked_until=row.get("locked_until"),
            attempts=row.get("attempts", 0),
            max_attempts=row.get("max_attempts", 0),
            last_error=row.get("last_error"),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )
