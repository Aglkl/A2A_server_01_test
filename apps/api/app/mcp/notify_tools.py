from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any, Protocol

import httpx

from app.core.config import Settings
from app.mcp.http_client import parse_retry_statuses, request_json
from app.mcp.signing import RequestSigner, build_signer


class NotifyProvider(Protocol):
    provider_name: str
    mode: str

    def send_notification(self, channel: str, title: str, content: str, receivers: list[str] | None = None) -> dict: ...

    def probe(self) -> dict: ...


class MockNotifyTools:
    provider_name = "mock_notify"
    mode = "mock"

    def send_notification(self, channel: str, title: str, content: str, receivers: list[str] | None = None) -> dict:
        return {
            "channel": channel,
            "title": title,
            "content": content,
            "receivers": receivers or [],
            "sent_at": datetime.now(UTC).isoformat(),
            "status": "sent",
        }

    def probe(self) -> dict:
        return {"status": "ok", "mode": self.mode, "provider": self.provider_name}


class HttpNotifyTools:
    provider_name = "http_notify"
    mode = "http"

    def __init__(
        self,
        base_url: str,
        api_token: str | None,
        timeout: float,
        verify_ssl: bool,
        endpoint_send: str,
        signer: RequestSigner,
        channel_paths: dict[str, str] | None = None,
        max_retries: int = 2,
        retry_backoff: float = 0.5,
        retry_backoff_max: float = 2.0,
        retry_statuses: list[int] | None = None,
        health_path: str = "/healthz",
        client: httpx.Client | None = None,
    ) -> None:
        headers = {"Accept": "application/json"}
        if api_token:
            headers["Authorization"] = f"Bearer {api_token}"
        self._endpoint_send = endpoint_send
        self._health_path = health_path
        self._signer = signer
        self._channel_paths = channel_paths or {}
        self._max_retries = max_retries
        self._retry_backoff = retry_backoff
        self._retry_backoff_max = retry_backoff_max
        self._retry_statuses = set(retry_statuses or ())
        self._client = client or httpx.Client(
            base_url=base_url.rstrip("/"),
            headers=headers,
            timeout=timeout,
            verify=verify_ssl,
        )

    def send_notification(self, channel: str, title: str, content: str, receivers: list[str] | None = None) -> dict:
        endpoint = self._channel_paths.get(channel, self._endpoint_send)
        payload = {"channel": channel, "title": title, "content": content, "receivers": receivers or []}
        body = json.dumps(payload, ensure_ascii=True, separators=(",", ":"), sort_keys=True)
        signature_headers = self._signer.sign("POST", endpoint, params=None, body=body)
        return request_json(
            self._client,
            "POST",
            endpoint,
            json_body=payload,
            headers=signature_headers,
            max_retries=self._max_retries,
            retry_backoff=self._retry_backoff,
            retry_backoff_max=self._retry_backoff_max,
            retry_statuses=self._retry_statuses,
        )

    def probe(self) -> dict:
        payload = request_json(
            self._client,
            "GET",
            self._health_path,
            headers=self._signer.sign("GET", self._health_path, params=None, body=None),
            max_retries=self._max_retries,
            retry_backoff=self._retry_backoff,
            retry_backoff_max=self._retry_backoff_max,
            retry_statuses=self._retry_statuses,
        )
        if isinstance(payload, dict) and "status" in payload:
            return payload
        return {"status": "ok", "payload": payload}


def build_notify_tools(settings: Settings, client: httpx.Client | None = None) -> NotifyProvider:
    retry_statuses = parse_retry_statuses(settings.api_retry_statuses)
    channel_paths = {
        "email": settings.notify_email_path,
        "feishu": settings.notify_feishu_path,
        "wecom": settings.notify_wecom_path,
        "webhook": settings.notify_webhook_path,
    }
    channel_paths = {key: value for key, value in channel_paths.items() if value}
    provider = settings.notify_provider.lower()
    if provider == "mock":
        return MockNotifyTools()
    if provider == "http":
        return HttpNotifyTools(
            base_url=settings.notify_api_base_url,
            api_token=settings.notify_api_token,
            timeout=settings.notify_api_timeout,
            verify_ssl=settings.notify_api_verify_ssl,
            endpoint_send=settings.notify_send_path,
            channel_paths=channel_paths,
            signer=build_signer(
                settings.notify_signing_scheme,
                settings.notify_signing_key,
                settings.notify_signing_secret,
            ),
            max_retries=settings.api_max_retries,
            retry_backoff=settings.api_retry_backoff,
            retry_backoff_max=settings.api_retry_backoff_max,
            retry_statuses=list(retry_statuses),
            health_path=settings.notify_health_path,
            client=client,
        )
    if settings.notify_api_base_url:
        return HttpNotifyTools(
            base_url=settings.notify_api_base_url,
            api_token=settings.notify_api_token,
            timeout=settings.notify_api_timeout,
            verify_ssl=settings.notify_api_verify_ssl,
            endpoint_send=settings.notify_send_path,
            channel_paths=channel_paths,
            signer=build_signer(
                settings.notify_signing_scheme,
                settings.notify_signing_key,
                settings.notify_signing_secret,
            ),
            max_retries=settings.api_max_retries,
            retry_backoff=settings.api_retry_backoff,
            retry_backoff_max=settings.api_retry_backoff_max,
            retry_statuses=list(retry_statuses),
            health_path=settings.notify_health_path,
            client=client,
        )
    return MockNotifyTools()
