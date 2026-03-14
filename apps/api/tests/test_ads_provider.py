import httpx

from app.core.config import Settings
from app.mcp.ads_tools import HttpAdsPlatformTools, build_ads_platform_tools
from app.mcp.signing import NoopSigner


def test_build_ads_provider_defaults_to_mock_without_base_url() -> None:
    settings = Settings(
        ads_provider="auto",
        ads_api_base_url="",
    )
    provider = build_ads_platform_tools(settings)
    assert provider.mode == "mock"


def test_http_ads_provider_calls_real_api_contract() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/ads/snapshot":
            return httpx.Response(200, json={"data": {"shop_id": request.url.params["shop_id"], "roi": 2.3}})
        if request.url.path == "/ads/campaigns":
            return httpx.Response(200, json=[{"campaign_id": "c1", "roi": 1.8}])
        return httpx.Response(404, json={"message": "not found"})

    transport = httpx.MockTransport(handler)
    client = httpx.Client(base_url="https://mock-ads.test", transport=transport)
    provider = HttpAdsPlatformTools(
        base_url="https://mock-ads.test",
        api_token="demo-token",
        timeout=5,
        verify_ssl=True,
        endpoint_ads_snapshot="/ads/snapshot",
        endpoint_campaigns="/ads/campaigns",
        signer=NoopSigner(),
        client=client,
    )

    snapshot = provider.query_ads_snapshot(shop_id="shop_001", time_range="7d")
    campaigns = provider.query_campaign_performance(shop_id="shop_001", time_range="7d")

    assert snapshot["shop_id"] == "shop_001"
    assert snapshot["roi"] == 2.3
    assert campaigns[0]["campaign_id"] == "c1"
