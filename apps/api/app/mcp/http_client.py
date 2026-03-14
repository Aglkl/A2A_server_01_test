from __future__ import annotations

import time
from typing import Any, Iterable

import httpx

DEFAULT_RETRY_STATUSES = {429, 500, 502, 503, 504}


class ProviderResponseError(RuntimeError):
    def __init__(self, code: str, message: str, status_code: int | None = None) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message
        self.status_code = status_code


def parse_retry_statuses(value: str | Iterable[int]) -> set[int]:
    if isinstance(value, str):
        statuses: set[int] = set()
        for item in value.split(","):
            item = item.strip()
            if not item:
                continue
            statuses.add(int(item))
        return statuses or DEFAULT_RETRY_STATUSES
    return {int(item) for item in value}


def extract_payload(response: httpx.Response) -> Any:
    try:
        payload = response.json()
    except ValueError as exc:  # pragma: no cover - 意外响应
        raise ProviderResponseError("invalid_response", "响应不是有效 JSON", response.status_code) from exc

    if isinstance(payload, dict) and "error" in payload and isinstance(payload["error"], dict):
        code = str(payload["error"].get("code") or "provider_error")
        message = str(payload["error"].get("message") or "provider error")
        raise ProviderResponseError(code, message, response.status_code)

    if isinstance(payload, dict) and "data" in payload:
        return payload["data"]
    return payload


def request_json(
    client: httpx.Client,
    method: str,
    endpoint: str,
    *,
    params: dict[str, Any] | None = None,
    json_body: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    max_retries: int = 2,
    retry_backoff: float = 0.5,
    retry_backoff_max: float = 2.0,
    retry_statuses: Iterable[int] | None = None,
) -> Any:
    statuses = set(retry_statuses or DEFAULT_RETRY_STATUSES)
    attempt = 0
    while True:
        try:
            response = client.request(method, endpoint, params=params, json=json_body, headers=headers)
        except httpx.RequestError as exc:
            if attempt >= max_retries:
                raise
            _sleep_with_backoff(attempt, retry_backoff, retry_backoff_max)
            attempt += 1
            continue

        if response.status_code in statuses:
            if attempt >= max_retries:
                response.raise_for_status()
            _sleep_for_retry(response, attempt, retry_backoff, retry_backoff_max)
            attempt += 1
            continue

        response.raise_for_status()
        return extract_payload(response)


def _sleep_with_backoff(attempt: int, retry_backoff: float, retry_backoff_max: float) -> None:
    delay = min(retry_backoff * (2**attempt), retry_backoff_max)
    if delay > 0:
        time.sleep(delay)


def _sleep_for_retry(
    response: httpx.Response,
    attempt: int,
    retry_backoff: float,
    retry_backoff_max: float,
) -> None:
    retry_after = response.headers.get("Retry-After")
    if retry_after:
        try:
            delay = float(retry_after)
            time.sleep(min(max(delay, 0.0), retry_backoff_max))
            return
        except ValueError:
            pass
    _sleep_with_backoff(attempt, retry_backoff, retry_backoff_max)
