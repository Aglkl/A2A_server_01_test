import os
import sys

from fastapi import FastAPI

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(CURRENT_DIR, "..", ".."))
API_APP_DIR = os.path.join(PROJECT_ROOT, "apps", "api")
if API_APP_DIR not in sys.path:
    sys.path.append(API_APP_DIR)

from app.core.config import settings
from app.mcp.notify_tools import build_notify_tools

tools = build_notify_tools(settings)
app = FastAPI(title="Operator_Hub MCP Notify")


@app.get("/healthz")
def healthz() -> dict[str, object]:
    return {
        "status": "ok",
        "service": "mcp_notify",
        "provider": {
            "provider_name": tools.provider_name,
            "mode": tools.mode,
            "base_url": settings.notify_api_base_url or None,
        },
    }


@app.post("/tools/send_notification")
def send_notification(payload: dict) -> dict:
    return tools.send_notification(
        channel=payload.get("channel", "console"),
        title=payload.get("title", "通知"),
        content=payload.get("content", ""),
        receivers=payload.get("receivers", []),
    )
