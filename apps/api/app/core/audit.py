from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx


class AuditLogger:
    def __init__(
        self,
        enabled: bool,
        path: str,
        webhook_url: str | None = None,
        webhook_timeout: float = 2.0,
        client: httpx.Client | None = None,
    ) -> None:
        self.enabled = enabled
        self.path = Path(path)
        self.webhook_url = webhook_url or ""
        self.webhook_timeout = webhook_timeout
        self._client = client
        if not self.path.is_absolute():
            project_root = Path(__file__).resolve().parents[4]
            self.path = project_root / self.path

    def log_event(self, event_type: str, payload: dict[str, Any]) -> None:
        if not self.enabled:
            return
        record = {
            "event_type": event_type,
            "timestamp": datetime.now(UTC).isoformat(),
            **payload,
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=True) + "\n")
        self._post_webhook(record)

    def _post_webhook(self, record: dict[str, Any]) -> None:
        if not self.webhook_url:
            return
        client = self._client or httpx.Client(timeout=self.webhook_timeout)
        try:
            client.post(self.webhook_url, json=record)
        except httpx.RequestError:
            return
