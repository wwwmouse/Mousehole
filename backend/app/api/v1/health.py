# 接口职责：健康检查与一键系统依赖诊断（DB / 默认模型 / Embedding / OCR / MCP）。

from __future__ import annotations

import time
from typing import Any

import httpx
from fastapi import APIRouter, Request
from sqlalchemy import text

from app.api.deps import DbSession
from app.modules.mcp import service as mcp_service
from app.modules.model import config as provider_config
from app.modules.model import runtime_services

router = APIRouter()


@router.get("/health")
def health(request: Request, db: DbSession) -> dict:
    database = "ok"
    try:
        db.execute(text("SELECT 1"))
    except Exception:  # pragma: no cover - depends on runtime environment
        database = "unavailable"
    return {
        "status": "ok",
        "app": "mousehole",
        "version": request.app.version,
        "database": database,
    }


def _ms_since(start: float) -> int:
    return int((time.perf_counter() - start) * 1000)


async def _probe_http(
    url: str, *, headers: dict[str, str] | None = None
) -> tuple[bool, int, str]:
    t0 = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(5.0, connect=3.0)) as client:
            resp = await client.get(url, headers=headers or {})
        ms = _ms_since(t0)
        if resp.status_code < 400:
            return True, ms, f"HTTP {resp.status_code}"
        return False, ms, f"HTTP {resp.status_code}"
    except httpx.HTTPError as exc:
        return False, _ms_since(t0), f"连接失败：{exc.__class__.__name__}"


@router.get("/health/diagnostics")
async def diagnostics(request: Request, db: DbSession) -> dict[str, Any]:
    """一键检测数据库、默认模型、Embedding、OCR 与 MCP 连接器健康状态。"""
    items: list[dict[str, Any]] = []

    # 1. Database
    t0 = time.perf_counter()
    try:
        db.execute(text("SELECT 1"))
        items.append(
            {
                "key": "database",
                "label": "数据库（PostgreSQL / SQLite）",
                "status": "ok",
                "latency_ms": _ms_since(t0),
                "message": "连接正常",
            }
        )
    except Exception as exc:  # noqa: BLE001
        items.append(
            {
                "key": "database",
                "label": "数据库（PostgreSQL / SQLite）",
                "status": "error",
                "latency_ms": _ms_since(t0),
                "message": f"不可用：{exc.__class__.__name__}",
            }
        )

    # 2. Default chat model
    default_sel = provider_config.get_default_model()
    if default_sel["provider"] and default_sel["model"]:
        pname = str(default_sel["provider"])
        mname = str(default_sel["model"])
        cfg = provider_config.get_provider(pname)
        probe_url = (
            cfg["base_url"].rstrip("/") + "/api/tags"
            if cfg["kind"] == "ollama"
            else cfg["base_url"].rstrip("/") + "/models"
        )
        headers = (
            {"Authorization": f"Bearer {cfg['api_key']}"}
            if cfg["kind"] == "openai" and cfg.get("api_key")
            else {}
        )
        ok, ms, msg = await _probe_http(probe_url, headers=headers)
        items.append(
            {
                "key": "default_model",
                "label": f"默认对话模型（{pname}/{mname}）",
                "status": "ok" if ok else "error",
                "latency_ms": ms,
                "message": f"可达（{msg}）" if ok else msg,
            }
        )
    else:
        items.append(
            {
                "key": "default_model",
                "label": "默认对话模型",
                "status": "warning",
                "latency_ms": 0,
                "message": "尚未配置可用模型",
            }
        )

    # 3. Embedding service
    emb = runtime_services.get_embedding_config()
    emb_base = emb["base_url"].rstrip("/")
    if emb["protocol"] == "openai":
        emb_url = f"{emb_base}/models"
        emb_headers = (
            {"Authorization": f"Bearer {emb['api_key']}"} if emb["api_key"] else {}
        )
    else:
        emb_url = f"{emb_base}/tags"
        emb_headers = {}
    ok, ms, msg = await _probe_http(emb_url, headers=emb_headers)
    items.append(
        {
            "key": "embedding",
            "label": f"Embedding（{emb['protocol']} · {emb['model']}）",
            "status": "ok" if ok else "warning",
            "latency_ms": ms,
            "message": f"可达（{msg}）" if ok else f"{msg}（全局快查将自动降级为词法检索）",
        }
    )

    # 4. OCR service
    ocr = runtime_services.get_ocr_config()
    if not ocr["enabled"]:
        items.append(
            {
                "key": "ocr",
                "label": "扫描件 OCR",
                "status": "disabled",
                "latency_ms": 0,
                "message": "已关闭（仅提取原生文本层）",
            }
        )
    else:
        ocr_headers = (
            {"Authorization": f"Bearer {ocr['api_key']}"} if ocr["api_key"] else {}
        )
        ok, ms, msg = await _probe_http(
            ocr["base_url"].rstrip("/") + "/models", headers=ocr_headers
        )
        items.append(
            {
                "key": "ocr",
                "label": f"扫描件 OCR（{ocr['model']}）",
                "status": "ok" if ok else "warning",
                "latency_ms": ms,
                "message": f"可达（{msg}）" if ok else msg,
            }
        )

    # 5. MCP servers summary
    servers = mcp_service.list_servers()
    enabled_servers = [s for s in servers if s.get("enabled")]
    items.append(
        {
            "key": "mcp",
            "label": "MCP 外部连接器",
            "status": "ok" if enabled_servers else "disabled",
            "latency_ms": 0,
            "message": (
                f"已启用 {len(enabled_servers)} / {len(servers)} 个连接器"
                if servers
                else "未配置外部连接器"
            ),
        }
    )

    overall = (
        "error"
        if any(item["status"] == "error" for item in items)
        else ("warning" if any(item["status"] == "warning" for item in items) else "ok")
    )
    return {
        "version": request.app.version,
        "overall": overall,
        "checks": items,
    }
