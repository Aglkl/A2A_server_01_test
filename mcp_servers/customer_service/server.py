import os
import sys

from fastapi import FastAPI

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(CURRENT_DIR, "..", ".."))
API_APP_DIR = os.path.join(PROJECT_ROOT, "apps", "api")
if API_APP_DIR not in sys.path:
    sys.path.append(API_APP_DIR)

from app.core.config import settings
from app.mcp.customer_service_tools import build_customer_service_tools

tools = build_customer_service_tools(settings)
app = FastAPI(title="Operator_Hub MCP Customer Service")


@app.get("/healthz")
def healthz() -> dict[str, object]:
    return {
        "status": "ok",
        "service": "mcp_customer_service",
        "provider": {
            "provider_name": tools.provider_name,
            "mode": tools.mode,
            "base_url": settings.customer_service_api_base_url or None,
        },
    }


@app.get("/tools/query_sessions")
def query_sessions(shop_id: str, time_range: str = "7d", limit: int = 5) -> list[dict]:
    return tools.query_sessions(shop_id=shop_id, time_range=time_range, limit=limit)


@app.get("/tools/query_after_sales")
def query_after_sales(shop_id: str, time_range: str = "7d") -> list[dict]:
    return tools.query_after_sales(shop_id=shop_id, time_range=time_range)
