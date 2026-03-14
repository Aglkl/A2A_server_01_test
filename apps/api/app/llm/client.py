from __future__ import annotations

import json
from typing import Any

import httpx

from app.core.llm_config import LLMSettings
from app.mcp.http_client import ProviderResponseError, request_json


class LLMClient:
    def __init__(self, settings: LLMSettings, client: httpx.Client | None = None) -> None:
        self.settings = settings
        headers = {
            "Accept": "application/json",
            "Authorization": f"Bearer {settings.api_key}",
        }
        self._client = client or httpx.Client(
            base_url=settings.base_url.rstrip("/"),
            headers=headers,
            timeout=settings.timeout,
        )

    def chat(self, system_prompt: str, user_prompt: str, *, temperature: float | None = None, max_tokens: int | None = None) -> dict:
        payload = {
            "model": self.settings.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": self.settings.temperature if temperature is None else temperature,
            "max_tokens": self.settings.max_tokens if max_tokens is None else max_tokens,
        }
        response = request_json(self._client, "POST", "/chat/completions", json_body=payload)
        if not isinstance(response, dict):
            raise ProviderResponseError("invalid_response", "LLM 返回结果不是对象")
        return response

    def chat_json(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> dict[str, Any]:
        response = self.chat(system_prompt, user_prompt, temperature=temperature, max_tokens=max_tokens)
        choices = response.get("choices")
        if not isinstance(choices, list) or not choices:
            raise ProviderResponseError("invalid_response", "LLM 返回缺少 choices")
        message = choices[0].get("message") if isinstance(choices[0], dict) else None
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str):
            raise ProviderResponseError("invalid_response", "LLM 返回缺少 message content")
        return _extract_json(content)


def _extract_json(content: str) -> dict[str, Any]:
    try:
        parsed = json.loads(content)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    start = content.find("{")
    end = content.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ProviderResponseError("invalid_json", "LLM 输出不包含 JSON 对象")
    snippet = content[start : end + 1]
    try:
        parsed = json.loads(snippet)
    except json.JSONDecodeError as exc:
        raise ProviderResponseError("invalid_json", "LLM 输出 JSON 解析失败") from exc
    if not isinstance(parsed, dict):
        raise ProviderResponseError("invalid_json", "LLM 输出不是 JSON 对象")
    return parsed
