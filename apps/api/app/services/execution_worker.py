from __future__ import annotations

import threading
import time

from app.schemas.queue import DispatchResult
from app.services.execution_gateway import ExecutionGatewayService


class ExecutionWorker:
    def __init__(
        self,
        gateway: ExecutionGatewayService,
        *,
        worker_id: str,
        poll_interval: float = 1.0,
        batch_size: int = 8,
        concurrency: int = 4,
    ) -> None:
        self.gateway = gateway
        self.worker_id = worker_id
        self.poll_interval = max(0.1, poll_interval)
        self.batch_size = max(1, batch_size)
        self.concurrency = max(1, concurrency)
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_result: DispatchResult | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, name=f"execution-worker-{self.worker_id}", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=timeout)

    def last_result(self) -> DispatchResult | None:
        return self._last_result

    def run_once(self) -> DispatchResult:
        result = self.gateway.dispatch_once(self.worker_id, self.batch_size, self.concurrency)
        self._last_result = result
        return result

    def _run(self) -> None:
        while not self._stop_event.is_set():
            result = self.run_once()
            if result.leased == 0:
                time.sleep(self.poll_interval)
