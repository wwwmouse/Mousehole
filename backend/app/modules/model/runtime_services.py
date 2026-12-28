# 模块职责：Embedding 与 OCR 运行时热配置（data_dir/runtime_services.json）。
# 优先级：runtime_services.json 显式配置 > .env / Settings 默认值。
# API Key 对外只返掩码，落盘时在 POSIX 环境设置为 0600。
from __future__ import annotations

import json
import os
import tempfile
import threading
from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.modules.model.config import mask_key
from app.shared.exceptions import UnprocessableError

SERVICES_FILENAME = "runtime_services.json"
VALID_EMBEDDING_PROTOCOLS = ("ollama", "openai")
_SERVICES_LOCK = threading.RLock()


def config_path() -> Path:
    return get_settings().data_dir / SERVICES_FILENAME


def _chmod_private(path: Path) -> None:
    if os.name == "posix":
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass


def _load_raw() -> dict[str, Any]:
    path = config_path()
    if not path.exists():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return raw if isinstance(raw, dict) else {}


def _save_raw(raw: dict[str, Any]) -> None:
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


def get_embedding_config() -> dict[str, Any]:
    """Return resolved Embedding config (runtime override > Settings default)."""
    settings = get_settings()
    stored = _load_raw().get("embedding")
    stored = stored if isinstance(stored, dict) else {}
    protocol = str(stored.get("protocol") or "ollama").strip().lower()
    if protocol not in VALID_EMBEDDING_PROTOCOLS:
        protocol = "ollama"
    base_url = str(stored.get("base_url") or settings.rag_embedding_base_url).strip()
    model = str(stored.get("model") or settings.rag_embedding_model).strip()
    api_key = str(stored.get("api_key") or "").strip()
    timeout_seconds = float(
        stored.get("timeout_seconds") or settings.rag_embedding_timeout_seconds
    )
    return {
        "protocol": protocol,
        "base_url": base_url,
        "model": model,
        "api_key": api_key,
        "timeout_seconds": timeout_seconds,
        "overridden": bool(stored),
    }


def get_ocr_config() -> dict[str, Any]:
    """Return resolved OCR VLM config (runtime override > Settings default)."""
    settings = get_settings()
    stored = _load_raw().get("ocr")
    stored = stored if isinstance(stored, dict) else {}
    enabled = bool(stored["enabled"]) if "enabled" in stored else bool(settings.ocr_enabled)
    base_url = str(stored.get("base_url") or settings.ocr_vlm_base_url).strip()
    model = str(stored.get("model") or settings.ocr_vlm_model).strip()
    api_key = str(
        stored["api_key"] if "api_key" in stored and stored["api_key"] is not None else settings.ocr_vlm_api_key
    ).strip()
    timeout_seconds = float(
        stored.get("timeout_seconds") or settings.ocr_vlm_timeout_seconds
    )
    max_tokens = int(stored.get("max_tokens") or settings.ocr_vlm_max_tokens)
    return {
        "enabled": enabled,
        "base_url": base_url,
        "model": model,
        "api_key": api_key,
        "timeout_seconds": timeout_seconds,
        "max_tokens": max_tokens,
        "overridden": bool(stored),
    }


def _public_embedding(cfg: dict[str, Any]) -> dict[str, Any]:
    return {
        "protocol": cfg["protocol"],
        "base_url": cfg["base_url"],
        "model": cfg["model"],
        "masked_key": mask_key(cfg["api_key"]),
        "has_key": bool(cfg["api_key"]),
        "timeout_seconds": cfg["timeout_seconds"],
        "overridden": cfg["overridden"],
    }


def _public_ocr(cfg: dict[str, Any]) -> dict[str, Any]:
    return {
        "enabled": cfg["enabled"],
        "base_url": cfg["base_url"],
        "model": cfg["model"],
        "masked_key": mask_key(cfg["api_key"]),
        "has_key": bool(cfg["api_key"]),
        "timeout_seconds": cfg["timeout_seconds"],
        "max_tokens": cfg["max_tokens"],
        "overridden": cfg["overridden"],
    }


def get_public_services() -> dict[str, Any]:
    return {
        "embedding": _public_embedding(get_embedding_config()),
        "ocr": _public_ocr(get_ocr_config()),
    }


def update_services(
    payload: dict[str, Any],
) -> tuple[dict[str, Any], bool]:
    """Update runtime Embedding / OCR config.

    Returns (public_services_dict, embedding_changed).
    """
    with _SERVICES_LOCK:
        return _update_services_locked(payload)


def _update_services_locked(
    payload: dict[str, Any],
) -> tuple[dict[str, Any], bool]:
    prev_emb = get_embedding_config()
    raw = _load_raw()

    emb_patch = payload.get("embedding")
    if isinstance(emb_patch, dict):
        emb_stored = raw.get("embedding")
        emb_stored = dict(emb_stored) if isinstance(emb_stored, dict) else {}
        if emb_patch.get("protocol") is not None:
            proto = str(emb_patch["protocol"]).strip().lower()
            if proto not in VALID_EMBEDDING_PROTOCOLS:
                raise UnprocessableError(
                    "Embedding 协议仅支持 ollama 或 openai",
                    details={"protocol": proto},
                )
            emb_stored["protocol"] = proto
        if emb_patch.get("base_url") is not None:
            base_url = str(emb_patch["base_url"]).strip()
            if not base_url:
                raise UnprocessableError("Embedding base_url 不能为空")
            emb_stored["base_url"] = base_url
        if emb_patch.get("model") is not None:
            model = str(emb_patch["model"]).strip()
            if not model:
                raise UnprocessableError("Embedding model 不能为空")
            emb_stored["model"] = model
        if emb_patch.get("api_key") is not None:
            emb_stored["api_key"] = str(emb_patch["api_key"]).strip()
        if emb_patch.get("timeout_seconds") is not None:
            timeout = float(emb_patch["timeout_seconds"])
            if timeout < 1 or timeout > 600:
                raise UnprocessableError("Embedding 超时需在 1–600 秒之间")
            emb_stored["timeout_seconds"] = timeout
        raw["embedding"] = emb_stored

    ocr_patch = payload.get("ocr")
    if isinstance(ocr_patch, dict):
        ocr_stored = raw.get("ocr")
        ocr_stored = dict(ocr_stored) if isinstance(ocr_stored, dict) else {}
        if ocr_patch.get("enabled") is not None:
            ocr_stored["enabled"] = bool(ocr_patch["enabled"])
        if ocr_patch.get("base_url") is not None:
            base_url = str(ocr_patch["base_url"]).strip()
            if not base_url:
                raise UnprocessableError("OCR base_url 不能为空")
            ocr_stored["base_url"] = base_url
        if ocr_patch.get("model") is not None:
            model = str(ocr_patch["model"]).strip()
            if not model:
                raise UnprocessableError("OCR model 不能为空")
            ocr_stored["model"] = model
        if ocr_patch.get("api_key") is not None:
            ocr_stored["api_key"] = str(ocr_patch["api_key"]).strip()
        if ocr_patch.get("timeout_seconds") is not None:
            timeout = float(ocr_patch["timeout_seconds"])
            if timeout < 1 or timeout > 600:
                raise UnprocessableError("OCR 超时需在 1–600 秒之间")
            ocr_stored["timeout_seconds"] = timeout
        if ocr_patch.get("max_tokens") is not None:
            max_tokens = int(ocr_patch["max_tokens"])
            if max_tokens < 256 or max_tokens > 32768:
                raise UnprocessableError("OCR max_tokens 需在 256–32768 之间")
            ocr_stored["max_tokens"] = max_tokens
        raw["ocr"] = ocr_stored

    _save_raw(raw)
    next_emb = get_embedding_config()
    embedding_changed = (
        prev_emb["protocol"] != next_emb["protocol"]
        or prev_emb["model"] != next_emb["model"]
    )
    return get_public_services(), embedding_changed
