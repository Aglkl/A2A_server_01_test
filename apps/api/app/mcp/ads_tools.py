from __future__ import annotations

from typing import Any, Protocol

import httpx

from app.core.config import Settings
from app.mcp.http_client import parse_retry_statuses, request_json
from app.mcp.signing import RequestSigner, build_signer


class AdsPlatformProvider(Protocol):
    provider_name: str
    mode: str

    def query_ads_snapshot(self, shop_id: str, time_range: str) -> dict: ...

    def query_campaign_performance(self, shop_id: str, time_range: str) -> list[dict]: ...

    def probe(self) -> dict: ...


class MockAdsPlatformTools:
    provider_name = "mock_ads_platform"
    mode = "mock"

    def query_ads_snapshot(self, shop_id: str, time_range: str) -> dict:
        return {
            "shop_id": shop_id,
            "time_range": time_range,
            "spend": 58230.0,
            "impressions": 386000,
            "clicks": 14820,
            "ctr": 0.0384,
            "roi": 2.76,
        }

    def query_campaign_performance(self, shop_id: str, time_range: str) -> list[dict]:
        return [
            {"campaign_id": "camp_001", "name": "春季家清大促", "spend": 22000, "roi": 2.12, "clicks": 5800},
            {"campaign_id": "camp_002", "name": "新品拉新计划", "spend": 18000, "roi": 1.84, "clicks": 4200},
            {"campaign_id": "camp_003", "name": "老客复购计划", "spend": 12000, "roi": 3.61, "clicks": 3100},
        ]

    def probe(self) -> dict:
        return {"status": "ok", "mode": self.mode, "provider": self.provider_name}


class HttpAdsPlatformTools:
    provider_name = "http_ads_platform"
    mode = "http"

    def __init__(
        self,
        base_url: str,
        api_token: str | None,
        timeout: float,
        verify_ssl: bool,
        endpoint_ads_snapshot: str,
        endpoint_campaigns: str,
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
        self._endpoint_ads_snapshot = endpoint_ads_snapshot
        self._endpoint_campaigns = endpoint_campaigns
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

    def query_ads_snapshot(self, shop_id: str, time_range: str) -> dict:
        payload = self._get(self._endpoint_ads_snapshot, params={"shop_id": shop_id, "time_range": time_range})
        if not isinstance(payload, dict):
            raise ValueError("广告快照接口返回格式错误，应为对象")
        return payload

    def query_campaign_performance(self, shop_id: str, time_range: str) -> list[dict]:
        payload = self._get(self._endpoint_campaigns, params={"shop_id": shop_id, "time_range": time_range})
        if isinstance(payload, dict) and "items" in payload:
            payload = payload["items"]
        if not isinstance(payload, list):
            raise ValueError("广告计划接口返回格式错误，应为数组")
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


def build_ads_platform_tools(settings: Settings, client: httpx.Client | None = None) -> AdsPlatformProvider:
    retry_statuses = parse_retry_statuses(settings.api_retry_statuses)
    provider = settings.ads_provider.lower()
    if provider == "mock":
        return MockAdsPlatformTools()
    if provider == "http":
        return HttpAdsPlatformTools(
            base_url=settings.ads_api_base_url,
            api_token=settings.ads_api_token,
            timeout=settings.ads_api_timeout,
            verify_ssl=settings.ads_api_verify_ssl,
            endpoint_ads_snapshot=settings.ads_snapshot_path,
            endpoint_campaigns=settings.ads_campaigns_path,
            signer=build_signer(
                settings.ads_signing_scheme,
                settings.ads_signing_key,
                settings.ads_signing_secret,
            ),
            max_retries=settings.api_max_retries,
            retry_backoff=settings.api_retry_backoff,
            retry_backoff_max=settings.api_retry_backoff_max,
            retry_statuses=list(retry_statuses),
            health_path=settings.ads_health_path,
            client=client,
        )
    if settings.ads_api_base_url:
        return HttpAdsPlatformTools(
            base_url=settings.ads_api_base_url,
            api_token=settings.ads_api_token,
            timeout=settings.ads_api_timeout,
            verify_ssl=settings.ads_api_verify_ssl,
            endpoint_ads_snapshot=settings.ads_snapshot_path,
            endpoint_campaigns=settings.ads_campaigns_path,
            signer=build_signer(
                settings.ads_signing_scheme,
                settings.ads_signing_key,
                settings.ads_signing_secret,
            ),
            max_retries=settings.api_max_retries,
            retry_backoff=settings.api_retry_backoff,
            retry_backoff_max=settings.api_retry_backoff_max,
            retry_statuses=list(retry_statuses),
            health_path=settings.ads_health_path,
            client=client,
        )
    return MockAdsPlatformTools()
