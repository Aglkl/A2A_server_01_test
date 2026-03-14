import os
import sys

from fastapi import FastAPI

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(CURRENT_DIR, "..", ".."))
API_APP_DIR = os.path.join(PROJECT_ROOT, "apps", "api")
if API_APP_DIR not in sys.path:
    sys.path.append(API_APP_DIR)

from app.core.config import settings
from app.mcp.knowledge_tools import build_knowledge_base_tools

tools = build_knowledge_base_tools(settings)
app = FastAPI(title="Operator_Hub MCP Knowledge Base")


@app.get("/healthz")
def healthz() -> dict[str, object]:
    return {
        "status": "ok",
        "service": "mcp_knowledge_base",
        "provider": {
            "provider_name": tools.provider_name,
            "mode": tools.mode,
            "base_url": settings.knowledge_api_base_url or None,
        },
    }


@app.get("/tools/search_documents")
def search_documents(query: str, limit: int = 3) -> list[dict]:
    return tools.search_documents(query=query, limit=limit)
