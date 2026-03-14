from __future__ import annotations

import base64
import hashlib
import hmac
import time
from typing import Any

import httpx

from app.mcp.http_client import ProviderResponseError


def build_feishu_payload(title: str, content: str, secret: str | None = None, timestamp: int | None = None) -> dict[str, Any]:
    ts = int(time.time()) if timestamp is None else int(timestamp)
    text = f"{title}\n{content}" if title else content
    payload: dict[str, Any] = {
        "msg_type": "text",
        "content": {"text": text},
    }
    if secret:
        payload["timestamp"] = str(ts)
        payload["sign"] = generate_feishu_sign(secret=secret, timestamp=ts)
    return payload


def generate_feishu_sign(secret: str, timestamp: int) -> str:
    string_to_sign = f"{timestamp}\n{secret}"
    hmac_code = hmac.new(string_to_sign.encode("utf-8"), digestmod=hashlib.sha256).digest()
    return base64.b64encode(hmac_code).decode("utf-8")


def send_feishu_webhook(
    webhook_url: str,
    title: str,
    content: str,
    *,
    secret: str | None = None,
    client: httpx.Client | None = None,
    timestamp: int | None = None,
) -> dict[str, Any]:
    payload = build_feishu_payload(title=title, content=content, secret=secret, timestamp=timestamp)
    http_client = client or httpx.Client()
    response = http_client.post(webhook_url, json=payload)
    response.raise_for_status()
    body: Any = response.json()
    if isinstance(body, dict) and body.get("code") not in (None, 0):
        message = str(body.get("msg") or body.get("message") or "feishu error")
        raise ProviderResponseError("feishu_error", message, response.status_code)
    if not isinstance(body, dict):
        raise ProviderResponseError("invalid_response", "feishu response is not json object", response.status_code)
    return body
