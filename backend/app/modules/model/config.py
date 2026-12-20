# 模块职责：Provider 配置的读写（JSON 文件 + 内置定义），Key 只以掩码对外。

from __future__ import annotations

import json
import os
import uuid
from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.shared.exceptions import NotFoundError, UnprocessableError

# Built-in provider definitions. Users only fill in api_key / base_url / models.
PROVIDER_DEFINITIONS: dict[str, dict[str, Any]] = {
    "deepseek": {
        "kind": "openai",
        "base_url": "https://api.deepseek.com",
        # Official model IDs (DeepSeek API Docs, 2026-11):
        # deepseek-flash = DeepSeek-V4.1-Flash, deepseek-v4-pro = DeepSeek-V4-Pro
        "default_model": "deepseek-flash",
        "models": ["deepseek-flash", "deepseek-v4-pro"],
    },
    "openai": {
        "kind": "openai",
        "base_url": "https://api.openai.com/v1",
        "default_model": "gpt-4o-mini",
        "models": ["gpt-4o-mini", "gpt-4o"],
    },
    "ollama": {
        "kind": "ollama",
        "base_url": None,
        "default_model": "llama3.2",
        "models": ["llama3.2"],
    },
}

CONFIG_FILENAME = "provider_config.json"

# 非对话/系统专用模型关键字（嵌入、重排、语音、生图、安全审核）
NON_CHAT_MODEL_TOKENS: tuple[str, ...] = (
    "embed",
    "bge-",
    "rerank",
    "whisper",
    "tts-",
    "dall-e",
    "moderation",
)


def _normalize_model_key(name: str) -> str:
    cleaned = name.strip().lower()
    if cleaned.endswith(":latest"):
        cleaned = cleaned[: -len(":latest")]
    return cleaned


def is_chat_model(model_name: str) -> bool:
    """判断模型是否适合作为对话/推理模型展示（排除嵌入、OCR VLM 与非文本生成模型）。"""
    normalized = _normalize_model_key(model_name)
    if not normalized:
        return False
    settings = get_settings()
    system_dedicated = {
        _normalize_model_key(settings.rag_embedding_model),
        _normalize_model_key(settings.ocr_vlm_model),
    }
    system_dedicated.discard("")
    if normalized in system_dedicated:
        return False
    return not any(token in normalized for token in NON_CHAT_MODEL_TOKENS)


def filter_chat_models(models: list[str]) -> list[str]:
    """过滤非对话模型并去重保持原序。"""
    seen: set[str] = set()
    result: list[str] = []
    for item in models:
        cleaned = str(item).strip()
        if not cleaned or cleaned in seen or not is_chat_model(cleaned):
            continue
        seen.add(cleaned)
        result.append(cleaned)
    return result


def config_path() -> Path:
    return get_settings().data_dir / CONFIG_FILENAME


def _load_raw() -> dict[str, Any]:
    path = config_path()
    if not path.exists():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return raw if isinstance(raw, dict) else {}


def _load() -> dict[str, dict[str, Any]]:
    providers = _load_raw().get("providers")
    return providers if isinstance(providers, dict) else {}


def _save_raw(raw: dict[str, Any]) -> None:
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(
        json.dumps(raw, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    os.replace(temp, path)


def _save(providers: dict[str, dict[str, Any]]) -> None:
    raw = _load_raw()
    raw["providers"] = providers
    _save_raw(raw)


def _merged(name: str, stored: dict[str, Any]) -> dict[str, Any]:
    definition = PROVIDER_DEFINITIONS[name]
    raw_models = stored.get("models")
    models = filter_chat_models(
        list(raw_models) if isinstance(raw_models, list) and raw_models else list(definition["models"])
    )
    candidate_default = stored.get("default_model") or definition["default_model"]
    default_model = (
        candidate_default
        if candidate_default and candidate_default in models
        else (models[0] if models else None)
    )
    default_base_url = (
        get_settings().ollama_base_url
        if name == "ollama"
        else str(definition["base_url"])
    )
    merged = {
        "name": name,
        "kind": definition["kind"],
        "base_url": stored.get("base_url") or default_base_url,
        "api_key": stored.get("api_key") or "",
        "models": models,
        "default_model": default_model,
        "stored": bool(stored),
    }
    return merged


def list_providers() -> list[dict[str, Any]]:
    stored = _load()
    return [
        _public(_merged(name, stored.get(name, {})))
        for name in PROVIDER_DEFINITIONS
    ]


def _public(config: dict[str, Any]) -> dict[str, Any]:
    key = config.get("api_key") or ""
    if config.get("kind") == "ollama":
        configured = bool(config.get("stored"))
    else:
        configured = bool(key)
    return {
        "name": config["name"],
        "kind": config["kind"],
        "base_url": config["base_url"],
        "configured": configured,
        "masked_key": mask_key(key),
        "models": config.get("models") or [],
        "default_model": config.get("default_model"),
    }


def mask_key(key: str) -> str:
    if not key:
        return ""
    if len(key) <= 8:
        return "••••••••"
    return f"••••••••{key[-4:]}"


def get_provider(name: str) -> dict[str, Any]:
    if name not in PROVIDER_DEFINITIONS:
        raise NotFoundError("未知的模型 Provider", details={"provider": name})
    stored = _load()
    return _merged(name, stored.get(name, {}))


def update_provider(name: str, payload: dict[str, Any]) -> dict[str, Any]:
    if name not in PROVIDER_DEFINITIONS:
        raise NotFoundError("未知的模型 Provider", details={"provider": name})
    stored = _load()
    current = stored.get(name, {})
    if payload.get("api_key") is not None:
        current["api_key"] = payload["api_key"].strip()
    if payload.get("base_url") is not None:
        base_url = payload["base_url"].strip()
        if not base_url:
            raise UnprocessableError("base_url 不能为空")
        current["base_url"] = base_url
    if payload.get("models") is not None:
        models = [str(item).strip() for item in payload["models"] if str(item).strip()]
        current["models"] = models
    if payload.get("default_model") is not None:
        current["default_model"] = payload["default_model"].strip() or None
    stored[name] = current
    _save(stored)
    return _public(_merged(name, current))


def is_configured(name: str) -> bool:
    config = get_provider(name)
    if config.get("kind") == "ollama":
        return bool(config.get("stored"))
    return bool(config.get("api_key"))


def available_models() -> list[dict[str, str]]:
    models: list[dict[str, str]] = []
    for provider in list_providers():
        if not provider["configured"]:
            continue
        for model in provider["models"]:
            models.append(
                {
                    "provider": provider["name"],
                    "model": model,
                    "label": f"{provider['name']} / {model}",
                }
            )
    return models


def get_default_model() -> dict[str, Any]:
    """返回全局生效的工作空间默认模型。

    优先读取 `provider_config.json` 中显式设置的 `default`；若未设置或所属 Provider
    不再可用，则回退到首个已配置 Provider 的默认模型（explicit=False）。
    """
    raw = _load_raw()
    explicit = raw.get("default")
    if isinstance(explicit, dict):
        provider_name = str(explicit.get("provider") or "").strip()
        model_name = str(explicit.get("model") or "").strip()
        if (
            provider_name in PROVIDER_DEFINITIONS
            and is_configured(provider_name)
            and model_name
        ):
            models = get_provider(provider_name).get("models") or []
            if model_name in models:
                return {
                    "provider": provider_name,
                    "model": model_name,
                    "explicit": True,
                }

    for provider in list_providers():
        if provider["configured"]:
            model = provider["default_model"] or (
                provider["models"][0] if provider["models"] else None
            )
            if model:
                return {
                    "provider": provider["name"],
                    "model": model,
                    "explicit": False,
                }
    return {"provider": None, "model": None, "explicit": False}


def set_default_model(provider: str, model: str) -> dict[str, Any]:
    """显式设置全局默认模型，对未覆盖模型的新/旧任务生效。"""
    provider_name = provider.strip()
    model_name = model.strip()
    if provider_name not in PROVIDER_DEFINITIONS:
        raise NotFoundError("未知的模型 Provider", details={"provider": provider_name})
    if not is_configured(provider_name):
        raise UnprocessableError(
            f"Provider {provider_name} 尚未配置完成，请先保存其配置后再设为默认",
            details={"provider": provider_name},
        )
    available = get_provider(provider_name).get("models") or []
    if not model_name or model_name not in available:
        raise UnprocessableError(
            f"模型 {model_name} 不在 {provider_name} 的可用模型列表中",
            details={"provider": provider_name, "model": model_name, "models": available},
        )
    raw = _load_raw()
    raw["default"] = {"provider": provider_name, "model": model_name}
    _save_raw(raw)
    return {"provider": provider_name, "model": model_name, "explicit": True}


def default_selection() -> tuple[str, str] | None:
    """Pick the workspace default provider/model when the Task has none configured."""
    resolved = get_default_model()
    if resolved["provider"] and resolved["model"]:
        return str(resolved["provider"]), str(resolved["model"])
    return None


def new_id() -> str:
    return uuid.uuid4().hex
