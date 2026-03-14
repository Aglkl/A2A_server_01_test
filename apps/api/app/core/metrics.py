from __future__ import annotations

import threading
from collections import defaultdict
from typing import DefaultDict


class MetricsStore:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._requests_total = 0
        self._errors_total = 0
        self._slow_total = 0
        self._by_status: DefaultDict[int, int] = defaultdict(int)
        self._by_path: DefaultDict[str, int] = defaultdict(int)

    def observe(self, path: str, status_code: int, duration_ms: float, slow_threshold_ms: float) -> None:
        with self._lock:
            self._requests_total += 1
            self._by_status[status_code] += 1
            self._by_path[path] += 1
            if status_code >= 500:
                self._errors_total += 1
            if duration_ms >= slow_threshold_ms:
                self._slow_total += 1

    def render_prometheus(self) -> str:
        lines = [
            "# HELP operator_hub_requests_total Total HTTP requests",
            "# TYPE operator_hub_requests_total counter",
            f"operator_hub_requests_total {self._requests_total}",
            "# HELP operator_hub_errors_total Total HTTP 5xx responses",
            "# TYPE operator_hub_errors_total counter",
            f"operator_hub_errors_total {self._errors_total}",
            "# HELP operator_hub_slow_requests_total Total slow HTTP requests",
            "# TYPE operator_hub_slow_requests_total counter",
            f"operator_hub_slow_requests_total {self._slow_total}",
        ]
        for status, count in sorted(self._by_status.items()):
            lines.append(
                f'operator_hub_requests_by_status_total{{status="{status}"}} {count}'
            )
        for path, count in sorted(self._by_path.items()):
            lines.append(
                f'operator_hub_requests_by_path_total{{path="{path}"}} {count}'
            )
        return "\n".join(lines) + "\n"
