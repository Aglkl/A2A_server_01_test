from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class LLMSettings:
    provider: str
    api_key: str
    base_url: str
    model: str
    timeout: float = 30.0
    temperature: float = 0.3
    max_tokens: int = 1024


def load_llm_settings(config_path: str | None = None) -> LLMSettings | None:
    if os.getenv("PYTEST_CURRENT_TEST") and os.getenv("LLM_ENABLE_IN_TESTS", "").lower() not in {"1", "true", "yes", "on"}:
        return None
    path = _resolve_config_path(config_path or os.getenv("LLM_CONFIG_PATH", "llm_config.json"))
    if not path.exists():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict):
        return None

    enabled = _read_bool(payload, "enabled", os.getenv("LLM_ENABLED"), True)
    if not enabled:
        return None

    provider = str(payload.get("provider") or os.getenv("LLM_PROVIDER") or "").strip()
    api_key = str(payload.get("api_key") or os.getenv("LLM_API_KEY") or "").strip()
    base_url = str(payload.get("base_url") or os.getenv("LLM_BASE_URL") or "").strip()
    model = str(payload.get("model") or os.getenv("LLM_MODEL") or "").strip()
    if not provider or not api_key or not base_url or not model:
        return None

    timeout = _read_float(payload, "timeout", os.getenv("LLM_TIMEOUT"), 30.0)
    temperature = _read_float(payload, "temperature", os.getenv("LLM_TEMPERATURE"), 0.3)
    max_tokens = _read_int(payload, "max_tokens", os.getenv("LLM_MAX_TOKENS"), 1024)

    return LLMSettings(
        provider=provider,
        api_key=api_key,
        base_url=base_url,
        model=model,
        timeout=timeout,
        temperature=temperature,
        max_tokens=max_tokens,
    )


def _resolve_config_path(path_value: str) -> Path:
    path = Path(path_value)
    if path.is_absolute():
        return path
    project_root = Path(__file__).resolve().parents[4]
    return project_root / path


def _read_float(payload: dict[str, Any], key: str, env_value: str | None, default: float) -> float:
    if key in payload:
        try:
            return float(payload[key])
        except (TypeError, ValueError):
            return default
    if env_value:
        try:
            return float(env_value)
        except ValueError:
            return default
    return default


def _read_int(payload: dict[str, Any], key: str, env_value: str | None, default: int) -> int:
    if key in payload:
        try:
            return int(payload[key])
        except (TypeError, ValueError):
            return default
    if env_value:
        try:
            return int(env_value)
        except ValueError:
            return default
    return default


def _read_bool(payload: dict[str, Any], key: str, env_value: str | None, default: bool) -> bool:
    if key in payload:
        return bool(payload[key])
    if env_value is not None:
        return env_value.lower() in {"1", "true", "yes", "on"}
    return default
