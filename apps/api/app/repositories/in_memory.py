from datetime import UTC, datetime, timedelta
from threading import Lock

from app.schemas.approvals import ApprovalActionRecord, ApprovalRecord
from app.schemas.events import TaskEventRecord
from app.schemas.queue import QueueItem, QueueStatus
from app.schemas.tasks import TaskRecord


class InMemoryTaskStore:
    def __init__(self) -> None:
        self._items: dict[str, TaskRecord] = {}

    def save(self, task: TaskRecord) -> TaskRecord:
        self._items[task.task_id] = task
        return task

    def get(self, task_id: str) -> TaskRecord | None:
        return self._items.get(task_id)

    def list_by_parent_task_id(self, parent_task_id: str) -> list[TaskRecord]:
        return [task for task in self._items.values() if task.parent_task_id == parent_task_id]


class InMemoryEventStore:
    def __init__(self) -> None:
        self._items: list[TaskEventRecord] = []

    def add(self, event: TaskEventRecord) -> TaskEventRecord:
        self._items.append(event)
        return event

    def list_by_task_id(self, task_id: str) -> list[TaskEventRecord]:
        return [event for event in self._items if event.task_id == task_id]


class InMemoryApprovalStore:
    def __init__(self) -> None:
        self._items: dict[str, ApprovalRecord] = {}
        self._actions: list[ApprovalActionRecord] = []

    def save(self, record: ApprovalRecord) -> ApprovalRecord:
        self._items[record.approval_id] = record
        return record

    def get(self, approval_id: str) -> ApprovalRecord | None:
        return self._items.get(approval_id)

    def add_action(self, action: ApprovalActionRecord) -> ApprovalActionRecord:
        self._actions.append(action)
        return action

    def list_actions(self, approval_id: str) -> list[ApprovalActionRecord]:
        return [action for action in self._actions if action.approval_id == approval_id]


class InMemoryQueueStore:
    def __init__(self) -> None:
        self._items: dict[str, QueueItem] = {}
        self._lock = Lock()

    def enqueue(self, item: QueueItem) -> QueueItem:
        with self._lock:
            self._items[item.queue_id] = item
        return item

    def save(self, item: QueueItem) -> QueueItem:
        with self._lock:
            self._items[item.queue_id] = item
        return item

    def get(self, queue_id: str) -> QueueItem | None:
        return self._items.get(queue_id)

    def list_by_parent_task_id(self, parent_task_id: str) -> list[QueueItem]:
        return [item for item in self._items.values() if item.parent_task_id == parent_task_id]

    def lease(self, worker_id: str, limit: int, lease_seconds: int) -> list[QueueItem]:
        now = datetime.now(UTC)
        leased: list[QueueItem] = []
        with self._lock:
            candidates = [
                item
                for item in self._items.values()
                if item.status == QueueStatus.pending
                and item.scheduled_at <= now
                and (item.locked_until is None or item.locked_until <= now)
            ]
            candidates.sort(key=lambda item: (item.scheduled_at, item.created_at))
            for item in candidates[:limit]:
                item.status = QueueStatus.leased
                item.locked_by = worker_id
                item.locked_until = now + timedelta(seconds=lease_seconds)
                item.attempts += 1
                item.updated_at = now
                leased.append(item)
        return leased

    def cancel_by_parent_task_id(self, parent_task_id: str, reason: str) -> int:
        now = datetime.now(UTC)
        cancelled = 0
        with self._lock:
            for item in self._items.values():
                if item.parent_task_id != parent_task_id:
                    continue
                if item.status in {QueueStatus.completed, QueueStatus.failed, QueueStatus.cancelled}:
                    continue
                item.status = QueueStatus.cancelled
                item.last_error = reason
                item.locked_by = None
                item.locked_until = None
                item.updated_at = now
                cancelled += 1
        return cancelled
