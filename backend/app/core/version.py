# 模块职责：集中提供应用版本号，优先读取仓库根级 VERSION 文件。
from __future__ import annotations

from pathlib import Path

FALLBACK_VERSION = "0.9.3"


def read_app_version() -> str:
    """Resolve app version from root VERSION file, falling back to FALLBACK_VERSION."""
    here = Path(__file__).resolve()
    for parent in here.parents:
        candidate = parent / "VERSION"
        if candidate.is_file():
            value = candidate.read_text(encoding="utf-8").strip()
            if value:
                return value
    return FALLBACK_VERSION


APP_VERSION = read_app_version()
