import os
import sys

from fastapi import FastAPI

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(CURRENT_DIR, "..", ".."))
API_APP_DIR = os.path.join(PROJECT_ROOT, "apps", "api")
if API_APP_DIR not in sys.path:
    sys.path.append(API_APP_DIR)

from app.core.config import settings
from app.mcp.ads_tools import build_ads_platform_tools

tools = build_ads_platform_tools(settings)
app = FastAPI(title="Operator_Hub MCP Ads Platform")


@app.get("/healthz")
def healthz() -> dict[str, object]:
    return {
        "status": "ok",
        "service": "mcp_ads_platform",
        "provider": {
            "provider_name": tools.provider_name,
            "mode": tools.mode,
            "base_url": settings.ads_api_base_url or None,
        },
    }


@app.get("/tools/query_ads_snapshot")
def query_ads_snapshot(shop_id: str, time_range: str = "7d") -> dict:
    return tools.query_ads_snapshot(shop_id=shop_id, time_range=time_range)


@app.get("/tools/query_campaign_performance")
def query_campaign_performance(shop_id: str, time_range: str = "7d") -> list[dict]:
    return tools.query_campaign_performance(shop_id=shop_id, time_range=time_range)
