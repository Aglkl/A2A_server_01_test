import httpx

from app.core.config import Settings
from app.mcp.ecommerce_tools import FakeStoreEcommercePlatformTools, HttpEcommercePlatformTools, build_ecommerce_platform_tools
from app.mcp.signing import NoopSigner


def test_build_provider_defaults_to_mock_without_base_url() -> None:
    settings = Settings(
        ecommerce_provider="auto",
        ecommerce_api_base_url="",
    )
    provider = build_ecommerce_platform_tools(settings)
    assert provider.mode == "mock"


def test_build_provider_uses_fakestore() -> None:
    settings = Settings(
        ecommerce_provider="fakestore",
        ecommerce_fakestore_base_url="https://fakestoreapi.com",
    )
    provider = build_ecommerce_platform_tools(settings)
    assert provider.mode == "fakestore"


def test_http_provider_calls_real_api_contract() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/shop/snapshot":
            return httpx.Response(200, json={"data": {"shop_id": request.url.params["shop_id"], "gmv": 1000}})
        if request.url.path == "/products/metrics":
            return httpx.Response(200, json={"items": [{"product_id": "p1", "conversion_rate": 0.02}]})
        if request.url.path == "/reviews":
            return httpx.Response(200, json=[{"review_id": "r1", "sentiment": "negative"}])
        return httpx.Response(404, json={"message": "not found"})

    transport = httpx.MockTransport(handler)
    client = httpx.Client(base_url="https://mock-platform.test", transport=transport)
    provider = HttpEcommercePlatformTools(
        base_url="https://mock-platform.test",
        api_token="demo-token",
        timeout=5,
        verify_ssl=True,
        endpoint_shop_snapshot="/shop/snapshot",
        endpoint_product_metrics="/products/metrics",
        endpoint_reviews="/reviews",
        signer=NoopSigner(),
        client=client,
    )

    snapshot = provider.query_shop_snapshot(shop_id="shop_001", time_range="7d")
    metrics = provider.query_product_metrics(shop_id="shop_001", time_range="7d")
    reviews = provider.query_reviews(shop_id="shop_001", limit=5)

    assert snapshot["shop_id"] == "shop_001"
    assert snapshot["gmv"] == 1000
    assert metrics[0]["product_id"] == "p1"
    assert reviews[0]["review_id"] == "r1"


def test_fakestore_provider_maps_products_and_carts() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/products":
            return httpx.Response(
                200,
                json=[
                    {"id": 1, "title": "Cable", "price": 19.9, "category": "electronics"},
                    {"id": 2, "title": "Shirt", "price": 29.9, "category": "men's clothing"},
                ],
            )
        if request.url.path == "/carts":
            return httpx.Response(
                200,
                json=[
                    {"id": 101, "products": [{"productId": 1, "quantity": 2}, {"productId": 2, "quantity": 1}]}
                ],
            )
        return httpx.Response(404, json={"message": "not found"})

    transport = httpx.MockTransport(handler)
    client = httpx.Client(base_url="https://fakestoreapi.com", transport=transport)
    provider = FakeStoreEcommercePlatformTools(
        base_url="https://fakestoreapi.com",
        api_token=None,
        timeout=5,
        verify_ssl=True,
        products_path="/products",
        carts_path="/carts",
        users_path="/users",
        auth_path="/auth/login",
        username="",
        password="",
        client=client,
    )

    snapshot = provider.query_shop_snapshot(shop_id="shop_001", time_range="7d")
    metrics = provider.query_product_metrics(shop_id="shop_001", time_range="7d")
    reviews = provider.query_reviews(shop_id="shop_001", limit=2)

    assert snapshot["orders"] == 1
    assert snapshot["gmv"] == 69.7
    assert len(metrics) == 2
    assert len(reviews) == 2
