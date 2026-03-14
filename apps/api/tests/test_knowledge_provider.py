import httpx
from pathlib import Path
from tempfile import TemporaryDirectory

from app.core.config import Settings
from app.mcp.knowledge_tools import HttpKnowledgeBaseTools, build_knowledge_base_tools
from app.mcp.signing import NoopSigner


def test_build_knowledge_provider_defaults_to_local_when_path_exists() -> None:
    settings = Settings(
        knowledge_provider="auto",
        knowledge_api_base_url="",
    )
    provider = build_knowledge_base_tools(settings)
    assert provider.mode == "local"


def test_build_knowledge_provider_defaults_to_mock_when_path_missing() -> None:
    settings = Settings(
        knowledge_provider="auto",
        knowledge_api_base_url="",
        knowledge_local_path="missing_kb_dir",
    )
    provider = build_knowledge_base_tools(settings)
    assert provider.mode == "mock"


def test_http_knowledge_provider_calls_real_api_contract() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/knowledge/search":
            return httpx.Response(200, json={"data": {"items": [{"doc_id": "kb_001", "title": "promo_sop"}]}})
        return httpx.Response(404, json={"message": "not found"})

    transport = httpx.MockTransport(handler)
    client = httpx.Client(base_url="https://mock-knowledge.test", transport=transport)
    provider = HttpKnowledgeBaseTools(
        base_url="https://mock-knowledge.test",
        api_token="demo-token",
        timeout=5,
        verify_ssl=True,
        endpoint_search="/knowledge/search",
        signer=NoopSigner(),
        client=client,
    )

    docs = provider.search_documents(query="promotion", limit=3)

    assert docs[0]["doc_id"] == "kb_001"


def test_local_knowledge_provider_searches_markdown() -> None:
    with TemporaryDirectory() as tmpdir:
        base = Path(tmpdir)
        (base / "ops.md").write_text(
            "---\n"
            "title: 运营SOP\n"
            "tags: 活动,促销\n"
            "---\n"
            "# 运营SOP\n\n活动预热需要提前排期。",
            encoding="utf-8",
        )
        settings = Settings(
            knowledge_provider="local",
            knowledge_local_path=str(base),
        )
        provider = build_knowledge_base_tools(settings)
        docs = provider.search_documents(query="预热", limit=3)
        assert docs
        assert docs[0]["title"] == "运营SOP"
        tagged = provider.search_documents(query="tag:活动 预热", limit=3)
        assert tagged
