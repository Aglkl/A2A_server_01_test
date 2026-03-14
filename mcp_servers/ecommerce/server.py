import os
import sys

from fastapi import FastAPI

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(CURRENT_DIR, "..", ".."))
API_APP_DIR = os.path.join(PROJECT_ROOT, "apps", "api")
if API_APP_DIR not in sys.path:
    sys.path.append(API_APP_DIR)

from app.core.config import settings
from app.mcp.ecommerce_tools import build_ecommerce_platform_tools

tools = build_ecommerce_platform_tools(settings)
app = FastAPI(title="Operator_Hub MCP Ecommerce Platform")


@app.get("/healthz")
def healthz() -> dict[str, str | dict | None]:
    base_url = (
        getattr(tools, "base_url", None)
        or settings.ecommerce_api_base_url
        or settings.ecommerce_fakestore_base_url
        or None
    )
    return {
        "status": "ok",
        "service": "mcp_ecommerce_platform",
        "provider": {
            "provider_name": tools.provider_name,
            "mode": tools.mode,
            "base_url": base_url,
        },
    }


@app.get("/tools/query_shop_snapshot")
def query_shop_snapshot(shop_id: str, time_range: str = "7d") -> dict:
    return tools.query_shop_snapshot(shop_id=shop_id, time_range=time_range)


@app.get("/tools/query_product_metrics")
def query_product_metrics(shop_id: str, time_range: str = "7d") -> list[dict]:
    return tools.query_product_metrics(shop_id=shop_id, time_range=time_range)


@app.get("/tools/query_reviews")
def query_reviews(shop_id: str, limit: int = 5) -> list[dict]:
    return tools.query_reviews(shop_id=shop_id, limit=limit)
