import httpx

from app.core.config import Settings
from app.mcp.customer_service_tools import HttpCustomerServiceTools, build_customer_service_tools
from app.mcp.signing import NoopSigner


def test_build_customer_service_provider_defaults_to_mock_without_base_url() -> None:
    settings = Settings(
        customer_service_provider="auto",
        customer_service_api_base_url="",
    )
    provider = build_customer_service_tools(settings)
    assert provider.mode == "mock"


def test_http_customer_service_provider_calls_real_api_contract() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/customer/sessions":
            return httpx.Response(200, json={"data": {"items": [{"session_id": "cs_001", "topic": "slow_delivery"}]}})
        if request.url.path == "/customer/after_sales":
            return httpx.Response(200, json=[{"ticket_id": "as_001", "reason": "包装破损"}])
        return httpx.Response(404, json={"message": "not found"})

    transport = httpx.MockTransport(handler)
    client = httpx.Client(base_url="https://mock-customer-service.test", transport=transport)
    provider = HttpCustomerServiceTools(
        base_url="https://mock-customer-service.test",
        api_token="demo-token",
        timeout=5,
        verify_ssl=True,
        endpoint_sessions="/customer/sessions",
        endpoint_after_sales="/customer/after_sales",
        signer=NoopSigner(),
        client=client,
    )

    sessions = provider.query_sessions(shop_id="shop_001", time_range="7d")
    tickets = provider.query_after_sales(shop_id="shop_001", time_range="7d")

    assert sessions[0]["session_id"] == "cs_001"
    assert sessions[0]["topic"] == "slow_delivery"
    assert tickets[0]["ticket_id"] == "as_001"
