from __future__ import annotations

from typing import Any, Protocol

import httpx

from app.core.config import Settings
from app.mcp.http_client import parse_retry_statuses, request_json
from app.mcp.signing import RequestSigner, build_signer


class CustomerServiceProvider(Protocol):
    provider_name: str
    mode: str

    def query_sessions(self, shop_id: str, time_range: str, limit: int = 5) -> list[dict]: ...

    def query_after_sales(self, shop_id: str, time_range: str) -> list[dict]: ...

    def probe(self) -> dict: ...


class MockCustomerServiceTools:
    provider_name = "mock_customer_service"
    mode = "mock"

    def query_sessions(self, shop_id: str, time_range: str, limit: int = 5) -> list[dict]:
        return [
            {"session_id": "cs_001", "topic": "物流慢", "sentiment": "negative", "resolved": False},
            {"session_id": "cs_002", "topic": "商品气味重", "sentiment": "negative", "resolved": True},
            {"session_id": "cs_003", "topic": "优惠券无法使用", "sentiment": "neutral", "resolved": True},
            {"session_id": "cs_004", "topic": "退货流程咨询", "sentiment": "negative", "resolved": False},
            {"session_id": "cs_005", "topic": "复购咨询", "sentiment": "positive", "resolved": True},
        ][:limit]

    def query_after_sales(self, shop_id: str, time_range: str) -> list[dict]:
        return [
            {"ticket_id": "as_001", "reason": "包装破损", "status": "open"},
            {"ticket_id": "as_002", "reason": "商品异味", "status": "open"},
            {"ticket_id": "as_003", "reason": "物流延迟", "status": "closed"},
        ]

    def probe(self) -> dict:
        return {"status": "ok", "mode": self.mode, "provider": self.provider_name}


class HttpCustomerServiceTools:
    provider_name = "http_customer_service"
    mode = "http"

    def __init__(
        self,
        base_url: str,
        api_token: str | None,
        timeout: float,
        verify_ssl: bool,
        endpoint_sessions: str,
        endpoint_after_sales: str,
        signer: RequestSigner,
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
        self._endpoint_sessions = endpoint_sessions
        self._endpoint_after_sales = endpoint_after_sales
        self._health_path = health_path
        self._signer = signer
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

    def query_sessions(self, shop_id: str, time_range: str, limit: int = 5) -> list[dict]:
        payload = self._get(self._endpoint_sessions, params={"shop_id": shop_id, "time_range": time_range, "limit": limit})
        if isinstance(payload, dict) and "items" in payload:
            payload = payload["items"]
        if not isinstance(payload, list):
            raise ValueError("客服会话接口返回格式错误，应为数组")
        return payload

    def query_after_sales(self, shop_id: str, time_range: str) -> list[dict]:
        payload = self._get(self._endpoint_after_sales, params={"shop_id": shop_id, "time_range": time_range})
        if isinstance(payload, dict) and "items" in payload:
            payload = payload["items"]
        if not isinstance(payload, list):
            raise ValueError("售后工单接口返回格式错误，应为数组")
        return payload

    def probe(self) -> dict:
        payload = self._get(self._health_path, params={})
        if isinstance(payload, dict) and "status" in payload:
            return payload
        return {"status": "ok", "payload": payload}

    def _get(self, endpoint: str, params: dict[str, Any]) -> Any:
        signature_headers = self._signer.sign("GET", endpoint, params=params, body=None)
        return request_json(
            self._client,
            "GET",
            endpoint,
            params=params,
            headers=signature_headers,
            max_retries=self._max_retries,
            retry_backoff=self._retry_backoff,
            retry_backoff_max=self._retry_backoff_max,
            retry_statuses=self._retry_statuses,
        )


def build_customer_service_tools(settings: Settings, client: httpx.Client | None = None) -> CustomerServiceProvider:
    retry_statuses = parse_retry_statuses(settings.api_retry_statuses)
    provider = settings.customer_service_provider.lower()
    if provider == "mock":
        return MockCustomerServiceTools()
    if provider == "http":
        return HttpCustomerServiceTools(
            base_url=settings.customer_service_api_base_url,
            api_token=settings.customer_service_api_token,
            timeout=settings.customer_service_api_timeout,
            verify_ssl=settings.customer_service_api_verify_ssl,
            endpoint_sessions=settings.customer_service_sessions_path,
            endpoint_after_sales=settings.customer_service_after_sales_path,
            signer=build_signer(
                settings.customer_service_signing_scheme,
                settings.customer_service_signing_key,
                settings.customer_service_signing_secret,
            ),
            max_retries=settings.api_max_retries,
            retry_backoff=settings.api_retry_backoff,
            retry_backoff_max=settings.api_retry_backoff_max,
            retry_statuses=list(retry_statuses),
            health_path=settings.customer_service_health_path,
            client=client,
        )
    if settings.customer_service_api_base_url:
        return HttpCustomerServiceTools(
            base_url=settings.customer_service_api_base_url,
            api_token=settings.customer_service_api_token,
            timeout=settings.customer_service_api_timeout,
            verify_ssl=settings.customer_service_api_verify_ssl,
            endpoint_sessions=settings.customer_service_sessions_path,
            endpoint_after_sales=settings.customer_service_after_sales_path,
            signer=build_signer(
                settings.customer_service_signing_scheme,
                settings.customer_service_signing_key,
                settings.customer_service_signing_secret,
            ),
            max_retries=settings.api_max_retries,
            retry_backoff=settings.api_retry_backoff,
            retry_backoff_max=settings.api_retry_backoff_max,
            retry_statuses=list(retry_statuses),
            health_path=settings.customer_service_health_path,
            client=client,
        )
    return MockCustomerServiceTools()
