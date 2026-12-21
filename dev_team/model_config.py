"""Safe runtime configuration for LiteLLM-backed agent models.

Model names are persisted as non-secret workspace metadata. API keys are accepted
only into the current process (or read from a provider environment variable) and
are never written to project files, chat transcripts, or audit records.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
MODEL_CONFIG_FILE = ROOT / "workspace" / "model_config.json"
DEFAULT_MODEL = "ollama_chat/qwen3:1.7b"
MODEL_ENV = "AI_DEV_MODEL"
UNIVERSAL_KEY_ENV = "AI_DEV_API_KEY"
MAX_MODEL_LENGTH = 200
MAX_API_KEY_LENGTH = 1_000
MODEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:/@-]{0,199}$")

PROVIDER_KEY_ENVS: dict[str, tuple[str, ...]] = {
    "openai": ("OPENAI_API_KEY",),
    "openrouter": ("OPENROUTER_API_KEY",),
    "anthropic": ("ANTHROPIC_API_KEY",),
    "gemini": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
    "google": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
    "groq": ("GROQ_API_KEY",),
    "mistral": ("MISTRAL_API_KEY",),
    "deepseek": ("DEEPSEEK_API_KEY",),
    "xai": ("XAI_API_KEY",),
    "together_ai": ("TOGETHERAI_API_KEY",),
    "azure": ("AZURE_API_KEY",),
}

_lock = RLock()
_runtime_key_envs: set[str] = set()
_revision = 0


@dataclass(frozen=True)
class ModelSettings:
    model: str
    provider: str
    key_env: str | None
    key_required: bool
    key_configured: bool
    key_source: str
    source: str
    revision: int


def _provider_for(model: str) -> str:
    provider = model.split("/", 1)[0].lower()
    if provider.startswith("ollama"):
        return "ollama"
    if provider == "gemini":
        return "gemini"
    if provider == "vertex_ai":
        return "google"
    return provider


def _key_envs(provider: str) -> tuple[str, ...]:
    return PROVIDER_KEY_ENVS.get(provider, (UNIVERSAL_KEY_ENV,))


def _load_metadata() -> dict[str, Any]:
    try:
        data = json.loads(MODEL_CONFIG_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _write_metadata(model: str, provider: str) -> None:
    MODEL_CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "model": model,
        "provider": provider,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "api_key_persisted": False,
    }
    fd, name = tempfile.mkstemp(prefix="model-config-", suffix=".tmp", dir=MODEL_CONFIG_FILE.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2)
            handle.write("\n")
        os.replace(name, MODEL_CONFIG_FILE)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def _selected_model() -> tuple[str, str]:
    env_model = os.environ.get(MODEL_ENV, "").strip()
    if env_model:
        return env_model, "environment"
    metadata = _load_metadata()
    configured = metadata.get("model")
    if isinstance(configured, str) and configured.strip():
        return configured.strip(), "workspace config"
    return DEFAULT_MODEL, "default"


def _validate_model(model: Any) -> str:
    if not isinstance(model, str):
        raise ValueError("model must be a string")
    value = model.strip()
    if not value or len(value) > MAX_MODEL_LENGTH or not MODEL_RE.fullmatch(value):
        raise ValueError("model contains unsupported characters or is too long")
    return value


def _validate_api_key(api_key: Any) -> str:
    if not isinstance(api_key, str):
        raise ValueError("api_key must be a string")
    value = api_key.strip()
    if not value or len(value) > MAX_API_KEY_LENGTH or any(ord(char) < 32 for char in value):
        raise ValueError("api_key is empty, too long, or contains control characters")
    return value


def get_model_settings() -> ModelSettings:
    with _lock:
        model, source = _selected_model()
        model = _validate_model(model)
        provider = _provider_for(model)
        envs = _key_envs(provider)
        configured_env = next((env for env in envs if os.environ.get(env)), None)
        key_env = None if provider in {"ollama", "lm_studio", "local"} else envs[0]
        return ModelSettings(
            model=model,
            provider=provider,
            key_env=key_env,
            key_required=provider not in {"ollama", "lm_studio", "local"},
            key_configured=configured_env is not None,
            key_source=("runtime" if configured_env in _runtime_key_envs else "environment") if configured_env else "not configured",
            source=source,
            revision=_revision,
        )


def model_status() -> dict[str, Any]:
    """Return dashboard-safe model status with no secret material."""
    settings = get_model_settings()
    return {
        "model": settings.model,
        "provider": settings.provider,
        "key_env": settings.key_env,
        "key_required": settings.key_required,
        "key_configured": settings.key_configured,
        "key_source": settings.key_source,
        "source": settings.source,
        "revision": settings.revision,
        "key_persisted": False,
    }


def configure_runtime(model: str | None = None, api_key: str | None = None, *, clear_api_key: bool = False) -> dict[str, Any]:
    """Apply a model and optional key to this process; never persist the key."""
    global _revision
    with _lock:
        current = get_model_settings()
        selected = _validate_model(model) if model is not None else current.model
        provider = _provider_for(selected)
        target_envs = _key_envs(provider)
        if clear_api_key or (selected != current.model and api_key is None):
            for env in tuple(_runtime_key_envs):
                os.environ.pop(env, None)
                _runtime_key_envs.discard(env)
        if api_key is not None:
            secret = _validate_api_key(api_key)
            if provider in {"ollama", "lm_studio", "local"}:
                raise ValueError("the selected local model does not accept an API key")
            for env in tuple(_runtime_key_envs):
                os.environ.pop(env, None)
                _runtime_key_envs.discard(env)
            for env in target_envs:
                os.environ[env] = secret
                _runtime_key_envs.add(env)
        if selected != current.model or model is not None:
            os.environ[MODEL_ENV] = selected
            _write_metadata(selected, provider)
        _revision += 1
        return model_status()


def clear_runtime_api_key() -> dict[str, Any]:
    return configure_runtime(clear_api_key=True)


def runtime_revision() -> int:
    return _revision


def build_model():
    """Create an ADK LiteLlm model after current environment configuration is loaded."""
    from google.adk.models.lite_llm import LiteLlm

    return LiteLlm(model=get_model_settings().model)
