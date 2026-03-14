import json

from app.core.llm_config import load_llm_settings


def test_load_llm_settings_from_file(tmp_path, monkeypatch) -> None:
    config_path = tmp_path / "llm_config.json"
    config_path.write_text(
        json.dumps(
            {
                "provider": "volcengine_ark",
                "api_key": "demo-key",
                "base_url": "https://example.com/api/v1",
                "model": "demo-model",
                "timeout": 10,
                "temperature": 0.2,
                "max_tokens": 256,
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("LLM_CONFIG_PATH", str(config_path))
    monkeypatch.setenv("LLM_ENABLE_IN_TESTS", "true")
    settings = load_llm_settings()
    assert settings is not None
    assert settings.provider == "volcengine_ark"
    assert settings.model == "demo-model"
    assert settings.max_tokens == 256


def test_load_llm_settings_missing_file(monkeypatch) -> None:
    monkeypatch.setenv("LLM_CONFIG_PATH", "non_existent.json")
    settings = load_llm_settings()
    assert settings is None
