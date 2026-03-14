from __future__ import annotations

from collections.abc import Iterable
from typing import Any, Protocol

import httpx

from app.core.config import Settings
from app.mcp.http_client import parse_retry_statuses, request_json
from app.mcp.signing import RequestSigner, build_signer


class EcommercePlatformProvider(Protocol):
    provider_name: str
    mode: str

    def query_shop_snapshot(self, shop_id: str, time_range: str) -> dict: ...

    def query_product_metrics(self, shop_id: str, time_range: str) -> list[dict]: ...

    def query_reviews(self, shop_id: str, limit: int = 5) -> list[dict]: ...

    def probe(self) -> dict: ...


class MockEcommercePlatformTools:
    provider_name = "mock_ecommerce_platform"
    mode = "mock"

    def query_shop_snapshot(self, shop_id: str, time_range: str) -> dict:
        return {
            "shop_id": shop_id,
            "time_range": time_range,
            "gmv": 286540.0,
            "orders": 1248,
            "refund_rate": 0.042,
            "conversion_rate": 0.031,
            "top_categories": ["家清", "个护", "厨房用品"],
        }

    def query_product_metrics(self, shop_id: str, time_range: str) -> list[dict]:
        return [
            {
                "product_id": "prod_1001",
                "product_name": "抑菌洗衣凝珠",
                "click_rate": 0.021,
                "conversion_rate": 0.018,
                "refund_rate": 0.051,
                "inventory_days": 38,
            },
            {
                "product_id": "prod_1002",
                "product_name": "厨房湿巾加量装",
                "click_rate": 0.038,
                "conversion_rate": 0.027,
                "refund_rate": 0.019,
                "inventory_days": 15,
            },
            {
                "product_id": "prod_1003",
                "product_name": "婴童衣物净",
                "click_rate": 0.017,
                "conversion_rate": 0.012,
                "refund_rate": 0.064,
                "inventory_days": 42,
            },
        ]

    def query_reviews(self, shop_id: str, limit: int = 5) -> list[dict]:
        samples = [
            {"review_id": "rv_1", "sentiment": "negative", "topic": "气味偏重", "score": 2},
            {"review_id": "rv_2", "sentiment": "negative", "topic": "包装破损", "score": 1},
            {"review_id": "rv_3", "sentiment": "positive", "topic": "去污效果好", "score": 5},
            {"review_id": "rv_4", "sentiment": "negative", "topic": "发货偏慢", "score": 2},
            {"review_id": "rv_5", "sentiment": "positive", "topic": "性价比高", "score": 5},
        ]
        return list(self._take(samples, limit))

    def probe(self) -> dict:
        return {"status": "ok", "mode": self.mode, "provider": self.provider_name}

    def _take(self, items: list[dict], limit: int) -> Iterable[dict]:
        for item in items[:limit]:
            yield item


class FakeStoreEcommercePlatformTools:
    provider_name = "fakestore_api"
    mode = "fakestore"

    def __init__(
        self,
        base_url: str,
        api_token: str | None,
        timeout: float,
        verify_ssl: bool,
        products_path: str,
        carts_path: str,
        users_path: str,
        auth_path: str,
        username: str | None,
        password: str | None,
        max_retries: int = 2,
        retry_backoff: float = 0.5,
        retry_backoff_max: float = 2.0,
        retry_statuses: Iterable[int] | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        headers = {"Accept": "application/json"}
        if api_token:
            headers["Authorization"] = f"Bearer {api_token}"
        self.base_url = base_url.rstrip("/")
        self._products_path = products_path
        self._carts_path = carts_path
        self._users_path = users_path
        self._auth_path = auth_path
        self._username = username or ""
        self._password = password or ""
        self._api_token = api_token or ""
        self._max_retries = max_retries
        self._retry_backoff = retry_backoff
        self._retry_backoff_max = retry_backoff_max
        self._retry_statuses = set(retry_statuses or ())
        self._client = client or httpx.Client(
            base_url=self.base_url,
            headers=headers,
            timeout=timeout,
            verify=verify_ssl,
        )

    def query_shop_snapshot(self, shop_id: str, time_range: str) -> dict:
        products = self._get_products()
        carts = self._get_carts()
        product_map = self._build_product_map(products)
        gmv, orders = self._calculate_gmv(carts, product_map)
        top_categories = self._top_categories(products)
        conversion_rate = self._estimate_conversion_rate(orders, len(products))
        refund_rate = self._estimate_refund_rate(products)
        return {
            "shop_id": shop_id,
            "time_range": time_range,
            "gmv": gmv,
            "orders": orders,
            "refund_rate": refund_rate,
            "conversion_rate": conversion_rate,
            "top_categories": top_categories,
        }

    def query_product_metrics(self, shop_id: str, time_range: str) -> list[dict]:
        products = self._get_products()
        metrics: list[dict] = []
        for product in products:
            if not isinstance(product, dict):
                continue
            product_id = product.get("id")
            product_name = product.get("title") or "未命名商品"
            price = _safe_float(product.get("price"))
            category = str(product.get("category") or "")
            metrics.append(
                {
                    "product_id": str(product_id),
                    "product_name": product_name,
                    "click_rate": self._calc_click_rate(price),
                    "conversion_rate": self._calc_conversion_rate(price),
                    "refund_rate": self._category_refund_rate(category),
                    "inventory_days": self._calc_inventory_days(product_id),
                }
            )
        return metrics

    def query_reviews(self, shop_id: str, limit: int = 5) -> list[dict]:
        products = self._get_products()
        products_sorted = sorted(products, key=lambda item: _safe_float(_get_dict_value(item, "price")), reverse=True)
        reviews: list[dict] = []
        for product in products_sorted[:limit]:
            if not isinstance(product, dict):
                continue
            review = self._build_review(product)
            reviews.append(review)
        if reviews and not any(review["sentiment"] == "negative" for review in reviews):
            reviews[0]["sentiment"] = "negative"
            reviews[0]["topic"] = "质量一般"
            reviews[0]["score"] = 2
        return reviews

    def probe(self) -> dict:
        products = self._get_products()
        return {"status": "ok", "mode": self.mode, "provider": self.provider_name, "products": len(products)}

    def _ensure_login(self) -> None:
        if self._api_token or not self._username or not self._password:
            return
        payload = request_json(
            self._client,
            "POST",
            self._auth_path,
            json_body={"username": self._username, "password": self._password},
            max_retries=self._max_retries,
            retry_backoff=self._retry_backoff,
            retry_backoff_max=self._retry_backoff_max,
            retry_statuses=self._retry_statuses,
        )
        if isinstance(payload, dict) and payload.get("token"):
            self._api_token = str(payload["token"])
            self._client.headers["Authorization"] = f"Bearer {self._api_token}"

    def _get_products(self) -> list[dict]:
        payload = self._get(self._products_path, params={})
        if not isinstance(payload, list):
            raise ValueError("FakeStore 商品接口返回格式错误，应为数组")
        return payload

    def _get_carts(self) -> list[dict]:
        payload = self._get(self._carts_path, params={})
        if not isinstance(payload, list):
            raise ValueError("FakeStore 购物车接口返回格式错误，应为数组")
        return payload

    def _get(self, endpoint: str, params: dict[str, Any]) -> Any:
        self._ensure_login()
        return request_json(
            self._client,
            "GET",
            endpoint,
            params=params,
            max_retries=self._max_retries,
            retry_backoff=self._retry_backoff,
            retry_backoff_max=self._retry_backoff_max,
            retry_statuses=self._retry_statuses,
        )

    def _build_product_map(self, products: list[dict]) -> dict[str, dict]:
        product_map: dict[str, dict] = {}
        for product in products:
            if not isinstance(product, dict):
                continue
            product_id = product.get("id")
            if product_id is None:
                continue
            product_map[str(product_id)] = product
        return product_map

    def _calculate_gmv(self, carts: list[dict], product_map: dict[str, dict]) -> tuple[float, int]:
        gmv = 0.0
        for cart in carts:
            if not isinstance(cart, dict):
                continue
            items = cart.get("products", [])
            if not isinstance(items, list):
                continue
            for item in items:
                if not isinstance(item, dict):
                    continue
                product_id = item.get("productId") or item.get("product_id") or item.get("id")
                quantity = _safe_float(item.get("quantity") or item.get("qty") or 1)
                price = item.get("price")
                if price is None and product_id is not None:
                    product = product_map.get(str(product_id))
                    if isinstance(product, dict):
                        price = product.get("price")
                gmv += _safe_float(price) * max(quantity, 1)
        return round(gmv, 2), len(carts)

    def _top_categories(self, products: list[dict]) -> list[str]:
        counter: dict[str, int] = {}
        for product in products:
            if not isinstance(product, dict):
                continue
            category = str(product.get("category") or "其他")
            counter[category] = counter.get(category, 0) + 1
        ranked = sorted(counter.items(), key=lambda item: (-item[1], item[0]))
        return [item[0] for item in ranked[:3]]

    def _estimate_conversion_rate(self, orders: int, product_count: int) -> float:
        if product_count <= 0:
            return 0.0
        raw = orders / max(1, product_count * 12)
        return round(min(0.08, max(0.005, raw)), 3)

    def _estimate_refund_rate(self, products: list[dict]) -> float:
        if not products:
            return 0.0
        avg_price = sum(_safe_float(product.get("price")) for product in products if isinstance(product, dict)) / max(
            1, len(products)
        )
        base = 0.02 + min(0.03, avg_price / 1000)
        return round(min(0.08, max(0.01, base)), 3)

    def _calc_click_rate(self, price: float) -> float:
        price = max(price, 1.0)
        return round(min(0.08, 0.015 + 25 / (price + 25) * 0.05), 3)

    def _calc_conversion_rate(self, price: float) -> float:
        price = max(price, 1.0)
        return round(min(0.06, 0.008 + 20 / (price + 20) * 0.04), 3)

    def _category_refund_rate(self, category: str) -> float:
        category = category.lower()
        if "electronics" in category:
            return 0.06
        if "jewel" in category:
            return 0.025
        if "men" in category or "women" in category:
            return 0.04
        return 0.03

    def _calc_inventory_days(self, product_id: Any) -> int:
        seed = _stable_hash(str(product_id))
        return 10 + seed % 40

    def _build_review(self, product: dict) -> dict:
        product_id = product.get("id")
        category = str(product.get("category") or "").lower()
        price = _safe_float(product.get("price"))
        if "electronics" in category:
            sentiment = "negative" if price > 100 else "positive"
            topic = "做工一般" if sentiment == "negative" else "功能齐全"
        elif "jewel" in category:
            sentiment = "negative" if price > 200 else "positive"
            topic = "性价比一般" if sentiment == "negative" else "外观精致"
        elif "men" in category or "women" in category:
            sentiment = "negative" if price > 60 else "positive"
            topic = "尺码偏差" if sentiment == "negative" else "面料舒适"
        else:
            sentiment = "positive"
            topic = "性价比高"
        score = 2 if sentiment == "negative" else 5
        return {
            "review_id": f"fs_{product_id}",
            "product_id": str(product_id),
            "sentiment": sentiment,
            "topic": topic,
            "score": score,
        }


class HttpEcommercePlatformTools:
    provider_name = "http_ecommerce_platform"
    mode = "http"

    def __init__(
        self,
        base_url: str,
        api_token: str | None,
        timeout: float,
        verify_ssl: bool,
        endpoint_shop_snapshot: str,
        endpoint_product_metrics: str,
        endpoint_reviews: str,
        signer: RequestSigner,
        max_retries: int = 2,
        retry_backoff: float = 0.5,
        retry_backoff_max: float = 2.0,
        retry_statuses: Iterable[int] | None = None,
        health_path: str = "/healthz",
        client: httpx.Client | None = None,
    ) -> None:
        headers = {"Accept": "application/json"}
        if api_token:
            headers["Authorization"] = f"Bearer {api_token}"
        self._base_url = base_url.rstrip("/")
        self.base_url = self._base_url
        self._endpoint_shop_snapshot = endpoint_shop_snapshot
        self._endpoint_product_metrics = endpoint_product_metrics
        self._endpoint_reviews = endpoint_reviews
        self._health_path = health_path
        self._signer = signer
        self._max_retries = max_retries
        self._retry_backoff = retry_backoff
        self._retry_backoff_max = retry_backoff_max
        self._retry_statuses = set(retry_statuses or ())
        self._client = client or httpx.Client(
            base_url=self._base_url,
            headers=headers,
            timeout=timeout,
            verify=verify_ssl,
        )

    def query_shop_snapshot(self, shop_id: str, time_range: str) -> dict:
        payload = self._get(self._endpoint_shop_snapshot, params={"shop_id": shop_id, "time_range": time_range})
        if not isinstance(payload, dict):
            raise ValueError("店铺快照接口返回格式错误，应为对象")
        return payload

    def query_product_metrics(self, shop_id: str, time_range: str) -> list[dict]:
        payload = self._get(self._endpoint_product_metrics, params={"shop_id": shop_id, "time_range": time_range})
        if isinstance(payload, dict) and "items" in payload:
            payload = payload["items"]
        if not isinstance(payload, list):
            raise ValueError("商品指标接口返回格式错误，应为数组")
        return payload

    def query_reviews(self, shop_id: str, limit: int = 5) -> list[dict]:
        payload = self._get(self._endpoint_reviews, params={"shop_id": shop_id, "limit": limit})
        if isinstance(payload, dict) and "items" in payload:
            payload = payload["items"]
        if not isinstance(payload, list):
            raise ValueError("评价接口返回格式错误，应为数组")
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


def build_ecommerce_platform_tools(
    settings: Settings,
    client: httpx.Client | None = None,
) -> EcommercePlatformProvider:
    retry_statuses = parse_retry_statuses(settings.api_retry_statuses)
    provider = settings.ecommerce_provider.lower()
    if provider == "mock":
        return MockEcommercePlatformTools()
    if provider == "fakestore":
        base_url = settings.ecommerce_fakestore_base_url or "https://fakestoreapi.com"
        return FakeStoreEcommercePlatformTools(
            base_url=base_url,
            api_token=settings.ecommerce_api_token,
            timeout=settings.ecommerce_api_timeout,
            verify_ssl=settings.ecommerce_api_verify_ssl,
            products_path=settings.ecommerce_fakestore_products_path,
            carts_path=settings.ecommerce_fakestore_carts_path,
            users_path=settings.ecommerce_fakestore_users_path,
            auth_path=settings.ecommerce_fakestore_auth_path,
            username=settings.ecommerce_fakestore_username,
            password=settings.ecommerce_fakestore_password,
            max_retries=settings.api_max_retries,
            retry_backoff=settings.api_retry_backoff,
            retry_backoff_max=settings.api_retry_backoff_max,
            retry_statuses=retry_statuses,
            client=client,
        )
    if provider == "http":
        return HttpEcommercePlatformTools(
            base_url=settings.ecommerce_api_base_url,
            api_token=settings.ecommerce_api_token,
            timeout=settings.ecommerce_api_timeout,
            verify_ssl=settings.ecommerce_api_verify_ssl,
            endpoint_shop_snapshot=settings.ecommerce_shop_snapshot_path,
            endpoint_product_metrics=settings.ecommerce_product_metrics_path,
            endpoint_reviews=settings.ecommerce_reviews_path,
            signer=build_signer(
                settings.ecommerce_signing_scheme,
                settings.ecommerce_signing_key,
                settings.ecommerce_signing_secret,
            ),
            max_retries=settings.api_max_retries,
            retry_backoff=settings.api_retry_backoff,
            retry_backoff_max=settings.api_retry_backoff_max,
            retry_statuses=retry_statuses,
            health_path=settings.ecommerce_health_path,
            client=client,
        )

    if settings.ecommerce_api_base_url:
        return HttpEcommercePlatformTools(
            base_url=settings.ecommerce_api_base_url,
            api_token=settings.ecommerce_api_token,
            timeout=settings.ecommerce_api_timeout,
            verify_ssl=settings.ecommerce_api_verify_ssl,
            endpoint_shop_snapshot=settings.ecommerce_shop_snapshot_path,
            endpoint_product_metrics=settings.ecommerce_product_metrics_path,
            endpoint_reviews=settings.ecommerce_reviews_path,
            signer=build_signer(
                settings.ecommerce_signing_scheme,
                settings.ecommerce_signing_key,
                settings.ecommerce_signing_secret,
            ),
            max_retries=settings.api_max_retries,
            retry_backoff=settings.api_retry_backoff,
            retry_backoff_max=settings.api_retry_backoff_max,
            retry_statuses=retry_statuses,
            health_path=settings.ecommerce_health_path,
            client=client,
        )
    if settings.ecommerce_fakestore_base_url:
        return FakeStoreEcommercePlatformTools(
            base_url=settings.ecommerce_fakestore_base_url,
            api_token=settings.ecommerce_api_token,
            timeout=settings.ecommerce_api_timeout,
            verify_ssl=settings.ecommerce_api_verify_ssl,
            products_path=settings.ecommerce_fakestore_products_path,
            carts_path=settings.ecommerce_fakestore_carts_path,
            users_path=settings.ecommerce_fakestore_users_path,
            auth_path=settings.ecommerce_fakestore_auth_path,
            username=settings.ecommerce_fakestore_username,
            password=settings.ecommerce_fakestore_password,
            max_retries=settings.api_max_retries,
            retry_backoff=settings.api_retry_backoff,
            retry_backoff_max=settings.api_retry_backoff_max,
            retry_statuses=retry_statuses,
            client=client,
        )
    return MockEcommercePlatformTools()


def _safe_float(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _stable_hash(value: str) -> int:
    return sum(ord(ch) for ch in value)


def _get_dict_value(item: Any, key: str) -> Any:
    if isinstance(item, dict):
        return item.get(key)
    return None
