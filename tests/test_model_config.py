from dev_team import model_config


def test_model_configuration_persists_model_but_not_key(tmp_path, monkeypatch):
    monkeypatch.setattr(model_config, "MODEL_CONFIG_FILE", tmp_path / "model_config.json")
    monkeypatch.delenv("AI_DEV_MODEL", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    model_config.clear_runtime_api_key()

    status = model_config.configure_runtime("openai/gpt-4o-mini", "test-secret-value")

    assert status["model"] == "openai/gpt-4o-mini"
    assert status["key_configured"] is True
    assert status["key_source"] == "runtime"
    assert "test-secret-value" not in str(status)
    saved = (tmp_path / "model_config.json").read_text(encoding="utf-8")
    assert "test-secret-value" not in saved
    assert '"api_key_persisted": false' in saved

    switched = model_config.configure_runtime("ollama_chat/qwen3:1.7b")
    assert switched["key_configured"] is False
    assert "OPENAI_API_KEY" not in model_config.os.environ
    model_config.clear_runtime_api_key()
    assert "OPENAI_API_KEY" not in model_config.os.environ


def test_local_model_rejects_api_key(tmp_path, monkeypatch):
    monkeypatch.setattr(model_config, "MODEL_CONFIG_FILE", tmp_path / "model_config.json")
    try:
        model_config.configure_runtime("ollama_chat/qwen3:1.7b", "not-for-ollama")
    except ValueError as exc:
        assert "local model" in str(exc)
    else:
        raise AssertionError("local models must not accept an API key")


def test_model_name_validation_rejects_injection(tmp_path, monkeypatch):
    monkeypatch.setattr(model_config, "MODEL_CONFIG_FILE", tmp_path / "model_config.json")
    try:
        model_config.configure_runtime("openai/gpt-4o-mini\nOPENAI_API_KEY=leak")
    except ValueError as exc:
        assert "unsupported" in str(exc)
    else:
        raise AssertionError("model names must reject control characters")
