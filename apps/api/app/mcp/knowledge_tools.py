from __future__ import annotations

from pathlib import Path
from typing import Any, Protocol

import httpx

from app.core.config import Settings
from app.mcp.http_client import parse_retry_statuses, request_json
from app.mcp.signing import RequestSigner, build_signer


class KnowledgeBaseProvider(Protocol):
    provider_name: str
    mode: str

    def search_documents(self, query: str, limit: int = 3) -> list[dict]: ...

    def probe(self) -> dict: ...


class MockKnowledgeBaseTools:
    provider_name = "mock_knowledge_base"
    mode = "mock"

    def search_documents(self, query: str, limit: int = 3) -> list[dict]:
        corpus = [
            {"doc_id": "kb_001", "title": "大促活动 SOP", "snippet": "活动预热期应提前 7 天投放种草内容，主会场资源位优先投放高转化商品。"},
            {"doc_id": "kb_002", "title": "客服差评处理规范", "snippet": "针对物流慢、包装破损等问题，应在 24 小时内完成补偿沟通并记录工单。"},
            {"doc_id": "kb_003", "title": "商品标题优化清单", "snippet": "标题应优先覆盖核心功效词、使用场景词和规格信息，避免堆砌无效属性。"},
            {"doc_id": "kb_004", "title": "日报周报模板", "snippet": "日报应包含 GMV、订单数、转化率、退款率、核心异常与建议动作。"},
        ]
        return corpus[:limit]

    def probe(self) -> dict:
        return {"status": "ok", "mode": self.mode, "provider": self.provider_name}


class LocalKnowledgeBaseTools:
    provider_name = "local_knowledge_base"
    mode = "local"

    def __init__(self, base_path: Path, glob_pattern: str, max_chars: int) -> None:
        self._base_path = base_path
        self._glob_pattern = glob_pattern
        self._max_chars = max(1000, max_chars)
        self._documents = self._load_documents()

    def search_documents(self, query: str, limit: int = 3) -> list[dict]:
        tokens, tag_filters = _split_query(query)
        if not tokens:
            return []
        results: list[tuple[int, dict]] = []
        for doc in self._documents:
            if tag_filters and not set(tag_filters).issubset(set(doc["tags"])):
                continue
            score, snippet = _score_and_snippet(doc["title"], doc["content"], tokens)
            if score <= 0:
                continue
            results.append(
                (
                    score,
                    {
                        "doc_id": doc["doc_id"],
                        "title": doc["title"],
                        "snippet": snippet,
                        "tags": doc["tags"],
                    },
                )
            )
        results.sort(key=lambda item: (-item[0], item[1]["title"]))
        return [item[1] for item in results[:limit]]

    def probe(self) -> dict:
        return {
            "status": "ok",
            "mode": self.mode,
            "provider": self.provider_name,
            "path": str(self._base_path),
            "documents": len(list(self._iter_files())),
        }

    def _iter_files(self) -> list[Path]:
        if not self._base_path.exists():
            return []
        return [path for path in self._base_path.glob(self._glob_pattern) if path.is_file()]

    def _load_documents(self) -> list[dict]:
        docs: list[dict] = []
        for path in self._iter_files():
            content = self._read_text(path)[: self._max_chars]
            meta, body = _parse_frontmatter(content)
            title = meta.get("title") or _extract_title(body) or path.stem
            tags = _parse_tags(meta.get("tags"))
            doc_id = str(path.relative_to(self._base_path)).replace("\\", "/")
            docs.append(
                {
                    "doc_id": doc_id,
                    "title": title,
                    "tags": tags,
                    "content": body,
                }
            )
        return docs

    def _read_text(self, path: Path) -> str:
        try:
            return path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            return path.read_text(encoding="utf-8", errors="ignore")


class HttpKnowledgeBaseTools:
    provider_name = "http_knowledge_base"
    mode = "http"

    def __init__(
        self,
        base_url: str,
        api_token: str | None,
        timeout: float,
        verify_ssl: bool,
        endpoint_search: str,
        signer: RequestSigner,
        max_retries: int = 2,
        retry_backoff: float = 0.5,
        retry_backoff_max: float = 2.0,
        retry_statuses: list[int] | None = None,
        health_path: str = "/healthz",
        client: httpx.Client | None = None,
    ) -> None:
        headers = {"Accept": "application/json"}
        if api_token:
            headers["Authorization"] = f"Bearer {api_token}"
        self._endpoint_search = endpoint_search
        self._health_path = health_path
        self._signer = signer
        self._max_retries = max_retries
        self._retry_backoff = retry_backoff
        self._retry_backoff_max = retry_backoff_max
        self._retry_statuses = set(retry_statuses or ())
        self._client = client or httpx.Client(
            base_url=base_url.rstrip("/"),
            headers=headers,
            timeout=timeout,
            verify=verify_ssl,
        )

    def search_documents(self, query: str, limit: int = 3) -> list[dict]:
        payload = self._get(self._endpoint_search, params={"query": query, "limit": limit})
        if isinstance(payload, dict) and "items" in payload:
            payload = payload["items"]
        if not isinstance(payload, list):
            raise ValueError("知识库检索接口返回格式错误，应为数组")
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


def build_knowledge_base_tools(settings: Settings, client: httpx.Client | None = None) -> KnowledgeBaseProvider:
    retry_statuses = parse_retry_statuses(settings.api_retry_statuses)
    provider = settings.knowledge_provider.lower()
    if provider == "mock":
        return MockKnowledgeBaseTools()
    if provider == "local":
        return LocalKnowledgeBaseTools(
            base_path=_resolve_local_path(settings.knowledge_local_path),
            glob_pattern=settings.knowledge_local_glob,
            max_chars=settings.knowledge_local_max_chars,
        )
    if provider == "http":
        return HttpKnowledgeBaseTools(
            base_url=settings.knowledge_api_base_url,
            api_token=settings.knowledge_api_token,
            timeout=settings.knowledge_api_timeout,
            verify_ssl=settings.knowledge_api_verify_ssl,
            endpoint_search=settings.knowledge_search_path,
            signer=build_signer(
                settings.knowledge_signing_scheme,
                settings.knowledge_signing_key,
                settings.knowledge_signing_secret,
            ),
            max_retries=settings.api_max_retries,
            retry_backoff=settings.api_retry_backoff,
            retry_backoff_max=settings.api_retry_backoff_max,
            retry_statuses=list(retry_statuses),
            health_path=settings.knowledge_health_path,
            client=client,
        )
    if settings.knowledge_api_base_url:
        return HttpKnowledgeBaseTools(
            base_url=settings.knowledge_api_base_url,
            api_token=settings.knowledge_api_token,
            timeout=settings.knowledge_api_timeout,
            verify_ssl=settings.knowledge_api_verify_ssl,
            endpoint_search=settings.knowledge_search_path,
            signer=build_signer(
                settings.knowledge_signing_scheme,
                settings.knowledge_signing_key,
                settings.knowledge_signing_secret,
            ),
            max_retries=settings.api_max_retries,
            retry_backoff=settings.api_retry_backoff,
            retry_backoff_max=settings.api_retry_backoff_max,
            retry_statuses=list(retry_statuses),
            health_path=settings.knowledge_health_path,
            client=client,
        )
    if settings.knowledge_local_path:
        local_path = _resolve_local_path(settings.knowledge_local_path)
        if local_path.exists():
            return LocalKnowledgeBaseTools(
                base_path=local_path,
                glob_pattern=settings.knowledge_local_glob,
                max_chars=settings.knowledge_local_max_chars,
            )
    return MockKnowledgeBaseTools()


def _resolve_local_path(value: str) -> Path:
    path = Path(value)
    if path.is_absolute():
        return path
    project_root = Path(__file__).resolve().parents[4]
    return project_root / path


def _split_query(query: str) -> tuple[list[str], list[str]]:
    query = query.strip()
    if not query:
        return [], []
    raw_tokens = [token.strip() for token in query.split() if token.strip()]
    if not raw_tokens:
        raw_tokens = [query]
    tags: list[str] = []
    tokens: list[str] = []
    for token in raw_tokens:
        if token.lower().startswith("tag:") or token.startswith("标签:"):
            tag_value = token.split(":", 1)[1].strip()
            if tag_value:
                tags.append(tag_value)
        else:
            tokens.append(token)
    if len(tokens) == 1 and " " not in query and len(tokens[0]) >= 2:
        tokens.extend(_build_bigrams(tokens[0], max_tokens=5))
    tokens = list(dict.fromkeys([query, *tokens]))
    return tokens, tags


def _score_and_snippet(title: str, content: str, tokens: list[str]) -> tuple[int, str]:
    lowered_title = title.lower()
    lowered = content.lower()
    score = 0
    hit_index = None
    for token in tokens:
        token_lower = token.lower()
        if not token_lower:
            continue
        title_count = lowered_title.count(token_lower)
        body_count = lowered.count(token_lower)
        if title_count or body_count:
            score += title_count * 3 + body_count
            if hit_index is None and body_count:
                hit_index = lowered.find(token_lower)
    if score <= 0:
        return 0, ""
    snippet = _build_snippet(content, hit_index or 0)
    return score, snippet


def _build_snippet(content: str, index: int, window: int = 80) -> str:
    start = max(0, index - window // 2)
    end = min(len(content), index + window // 2)
    snippet = content[start:end].replace("\n", " ").strip()
    return snippet[: window + 20]


def _extract_title(content: str) -> str:
    for line in content.splitlines():
        line = line.strip()
        if line.startswith("# "):
            return line[2:].strip()
    return ""


def _parse_frontmatter(content: str) -> tuple[dict[str, str], str]:
    lines = content.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, content
    meta: dict[str, str] = {}
    body_start = 0
    for idx in range(1, len(lines)):
        line = lines[idx].strip()
        if line == "---":
            body_start = idx + 1
            break
        if ":" in line:
            key, value = line.split(":", 1)
            meta[key.strip().lower()] = value.strip()
    body = "\n".join(lines[body_start:])
    return meta, body


def _parse_tags(value: str | None) -> list[str]:
    if not value:
        return []
    raw = value.strip().strip("[]")
    parts = [item.strip() for item in raw.replace("，", ",").split(",") if item.strip()]
    return parts


def _build_bigrams(text: str, max_tokens: int = 5) -> list[str]:
    if len(text) < 2:
        return []
    tokens: list[str] = []
    for i in range(len(text) - 1):
        tokens.append(text[i : i + 2])
        if len(tokens) >= max_tokens:
            break
    return tokens
