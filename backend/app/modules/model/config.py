# 模块职责：Provider 配置的读写（内置模板 + 自定义 OpenAI 兼容服务），Key 只以掩码对外。

from __future__ import annotations

import json
import os
import re
import tempfile
import threading
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from app.core.config import get_settings
from app.shared.exceptions import ConflictError, NotFoundError, UnprocessableError

# Built-in provider definitions (cannot be deleted).
PROVIDER_DEFINITIONS: dict[str, dict[str, Any]] = {
    "deepseek": {
        "kind": "openai",
        "base_url": "https://api.deepseek.com",
        "default_model": "deepseek-flash",
        "models": ["deepseek-flash", "deepseek-v4-pro"],
        "label": "DeepSeek",
    },
    "openai": {
        "kind": "openai",
        "base_url": "https://api.openai.com/v1",
        "default_model": "gpt-4o-mini",
        "models": ["gpt-4o-mini", "gpt-4o"],
        "label": "OpenAI",
    },
    "ollama": {
        "kind": "ollama",
        "base_url": None,
        "default_model": "llama3.2",
        "models": ["llama3.2"],
        "label": "Ollama（本地）",
    },
}

# Quick-add templates for arbitrary OpenAI-compatible endpoints.
PROVIDER_TEMPLATES: list[dict[str, Any]] = [
    {
        "name": "siliconflow",
        "label": "硅基流动 SiliconFlow",
        "base_url": "https://api.siliconflow.cn/v1",
        "models": ["Qwen/Qwen2.5-72B-Instruct", "deepseek-ai/DeepSeek-V3"],
    },
    {
        "name": "openrouter",
        "label": "OpenRouter",
        "base_url": "https://openrouter.ai/api/v1",
        "models": ["openai/gpt-4o-mini", "anthropic/claude-3.5-sonnet"],
    },
    {
        "name": "dashscope",
        "label": "阿里云百炼 DashScope",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "models": ["qwen-plus", "qwen-max"],
    },
    {
        "name": "lmstudio",
        "label": "LM Studio（本地）",
        "base_url": "http://127.0.0.1:1234/v1",
        "models": [],
    },
    {
        "name": "vllm",
        "label": "vLLM（本地/内网）",
        "base_url": "http://127.0.0.1:8000/v1",
        "models": [],
    },
]

_PROVIDER_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,48}$")

CONFIG_FILENAME = "provider_config.json"
_PROVIDER_LOCK = threading.RLock()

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


def _chmod_private(path: Path) -> None:
    if os.name == "posix":
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass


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
    with _PROVIDER_LOCK:
        path = config_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(raw, ensure_ascii=False, indent=2)
        fd, temp_str = tempfile.mkstemp(
            dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp"
        )
        temp = Path(temp_str)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(payload)
                handle.flush()
            _chmod_private(temp)
            os.replace(temp, path)
            _chmod_private(path)
        except Exception:
            temp.unlink(missing_ok=True)
            raise


def _save(providers: dict[str, dict[str, Any]]) -> None:
    raw = _load_raw()
    raw["providers"] = providers
    _save_raw(raw)


def _all_names(stored: dict[str, dict[str, Any]]) -> list[str]:
    names = list(PROVIDER_DEFINITIONS.keys())
    for key in stored:
        if key not in PROVIDER_DEFINITIONS and isinstance(stored.get(key), dict):
            names.append(key)
    return names


def _merged(name: str, stored: dict[str, Any]) -> dict[str, Any]:
    is_builtin = name in PROVIDER_DEFINITIONS
    definition = PROVIDER_DEFINITIONS.get(
        name,
        {
            "kind": "openai",
            "base_url": "",
            "default_model": None,
            "models": [],
            "label": name,
        },
    )
    raw_models = stored.get("models")
    models = filter_chat_models(
        list(raw_models)
        if isinstance(raw_models, list) and raw_models
        else list(definition["models"])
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
    return {
        "name": name,
        "label": str(stored.get("label") or definition.get("label") or name),
        "kind": str(stored.get("kind") or definition["kind"]) if not is_builtin else definition["kind"],
        "base_url": stored.get("base_url") or default_base_url,
        "api_key": stored.get("api_key") or "",
        "models": models,
        "default_model": default_model,
        "stored": bool(stored),
        "is_builtin": is_builtin,
    }


def list_providers() -> list[dict[str, Any]]:
    stored = _load()
    return [
        _public(_merged(name, stored.get(name, {})))
        for name in _all_names(stored)
    ]


def list_templates() -> list[dict[str, Any]]:
    return [dict(item) for item in PROVIDER_TEMPLATES]


def _public(config: dict[str, Any]) -> dict[str, Any]:
    key = config.get("api_key") or ""
    if config.get("kind") == "ollama":
        configured = bool(config.get("stored"))
    else:
        configured = bool(key) or not config.get("is_builtin", True) and bool(config.get("base_url"))
    return {
        "name": config["name"],
        "label": config.get("label") or config["name"],
        "kind": config["kind"],
        "base_url": config["base_url"],
        "configured": configured,
        "masked_key": mask_key(key),
        "models": config.get("models") or [],
        "default_model": config.get("default_model"),
        "is_builtin": bool(config.get("is_builtin", True)),
    }


def mask_key(key: str) -> str:
    if not key:
        return ""
    if len(key) <= 8:
        return "••••••••"
    return f"••••••••{key[-4:]}"


def get_provider(name: str) -> dict[str, Any]:
    stored = _load()
    if name not in PROVIDER_DEFINITIONS and name not in stored:
        raise NotFoundError("未知的模型 Provider", details={"provider": name})
    return _merged(name, stored.get(name, {}))


def validate_service_base_url(raw: Any, *, label: str = "base_url") -> str:
    """Validate http/https base_url with non-empty host and no control chars."""
    cleaned = str(raw or "").strip()
    if not cleaned:
        raise UnprocessableError(f"{label} 不能为空")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in cleaned):
        raise UnprocessableError(f"{label} 不能包含控制字符")
    parsed = urlsplit(cleaned)
    if parsed.scheme not in ("http", "https") or not parsed.netloc or not parsed.hostname:
        raise UnprocessableError(f"{label} 必须为有效的 http:// 或 https:// 地址")
    return cleaned


def create_provider(payload: dict[str, Any]) -> dict[str, Any]:
    """Create a custom OpenAI-compatible provider."""
    name = str(payload.get("name") or "").strip().lower()
    if not _PROVIDER_NAME_RE.match(name):
        raise UnprocessableError(
            "Provider 标识需为 2–49 位小写字母/数字/短横线/下划线，且以字母或数字开头",
            details={"name": name},
        )
    base_url = validate_service_base_url(payload.get("base_url"), label="base_url")
    raw_models = payload.get("models") or []
    models = [str(item).strip() for item in raw_models if str(item).strip()]
    default_model = str(payload.get("default_model") or "").strip() or (models[0] if models else None)
    entry: dict[str, Any] = {
        "kind": "openai",
        "label": str(payload.get("label") or name).strip() or name,
        "base_url": base_url,
        "api_key": str(payload.get("api_key") or "").strip(),
        "models": models,
        "default_model": default_model,
    }
    with _PROVIDER_LOCK:
        stored = _load()
        if name in PROVIDER_DEFINITIONS or name in stored:
            raise ConflictError("同名 Provider 已存在", details={"name": name})
        stored[name] = entry
        _save(stored)
    return _public(_merged(name, entry))


def update_provider(name: str, payload: dict[str, Any]) -> dict[str, Any]:
    with _PROVIDER_LOCK:
        stored = _load()
        if name not in PROVIDER_DEFINITIONS and name not in stored:
            raise NotFoundError("未知的模型 Provider", details={"provider": name})
        current = dict(stored.get(name, {}))
        if payload.get("label") is not None and name not in PROVIDER_DEFINITIONS:
            current["label"] = str(payload["label"]).strip() or name
        if payload.get("api_key") is not None:
            current["api_key"] = payload["api_key"].strip()
        if payload.get("base_url") is not None:
            current["base_url"] = validate_service_base_url(
                payload["base_url"], label="base_url"
            )
        if payload.get("models") is not None:
            models = [str(item).strip() for item in payload["models"] if str(item).strip()]
            current["models"] = models
        if payload.get("default_model") is not None:
            current["default_model"] = payload["default_model"].strip() or None
        stored[name] = current
        _save(stored)
    return _public(_merged(name, current))


def delete_provider(name: str) -> None:
    """Delete a custom provider; built-in providers cannot be deleted."""
    if name in PROVIDER_DEFINITIONS:
        raise UnprocessableError(
            f"内置 Provider「{name}」不可删除",
            details={"provider": name},
        )
    with _PROVIDER_LOCK:
        raw = _load_raw()
        providers = raw.get("providers")
        if not isinstance(providers, dict) or name not in providers:
            raise NotFoundError("未知的模型 Provider", details={"provider": name})
        del providers[name]
        raw["providers"] = providers
        explicit = raw.get("default")
        if isinstance(explicit, dict) and str(explicit.get("provider") or "").strip() == name:
            raw.pop("default", None)
        _save_raw(raw)


def is_configured(name: str) -> bool:
    config = get_provider(name)
    if config.get("kind") == "ollama":
        return bool(config.get("stored"))
    if not config.get("is_builtin", True):
        return bool(config.get("api_key")) or bool(config.get("base_url"))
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
    """返回全局生效的工作空间默认模型。"""
    raw = _load_raw()
    stored = _load()
    explicit = raw.get("default")
    if isinstance(explicit, dict):
        provider_name = str(explicit.get("provider") or "").strip()
        model_name = str(explicit.get("model") or "").strip()
        if (
            (provider_name in PROVIDER_DEFINITIONS or provider_name in stored)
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
    with _PROVIDER_LOCK:
        stored = _load()
        if provider_name not in PROVIDER_DEFINITIONS and provider_name not in stored:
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
    resolved = get_default_model()
    if resolved["provider"] and resolved["model"]:
        return str(resolved["provider"]), str(resolved["model"])
    return None


def new_id() -> str:
    return uuid.uuid4().hex
