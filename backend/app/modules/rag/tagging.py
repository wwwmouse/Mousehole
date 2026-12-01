# 模块职责：文档标签抽取（structured outputs）：类型 / 关键词 / 摘要 / 语言。
# 对外函数：
# - build_outline(pages, *, max_chars, excerpt_chars)：把文档压缩成打标用大纲。
# - extract_tags(pages, *, filename, file_type, physical)：调模型并返回校验后的标签。
# 规则：
# - 输出必须通过 Pydantic 校验；不合法重试一次，仍失败则显式抛 ProviderError；
# - 未配置 Provider 抛 ProviderNotConfiguredError，由调用方记为 skipped（不影响索引）；
# - 这里同步执行（asyncio.run），调用方应位于 worker 线程；不要在事件循环里直接调用。
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, Field, ValidationError, field_validator

from app.core.config import get_settings
from app.modules.model import config as provider_config
from app.modules.model import service as model_service
from app.modules.rag.markdown_blocks import (
    BLOCK_HEADING,
    BLOCK_TABLE,
    parse_markdown_pages,
)
from app.shared.enums import FILE_DOC_TYPES
from app.shared.exceptions import ProviderError, ProviderNotConfiguredError

_SYSTEM_PROMPT = (
    "你是知识库文档分析助手。只输出一个 JSON 对象，不要输出 Markdown、"
    "解释或代码围栏。字段要求："
    "doc_type 取以下之一：teaching_material, policy, finance, contract, "
    "report, notes, paper, other；"
    "keywords 为 3-8 个短词（每个不超过 20 字）；"
    "summary 不超过 120 字；language 取 zh、en、mixed、other 之一。"
)


class ProfileTags(BaseModel):
    """LLM 输出的标签；本地校验与规范化，避免脏值入库。"""

    doc_type: str = "other"
    keywords: list[str] = Field(default_factory=list)
    summary: str = ""
    language: str = "other"

    @field_validator("doc_type")
    @classmethod
    def _normalize_doc_type(cls, value: str) -> str:
        return value if value in FILE_DOC_TYPES else "other"

    @field_validator("keywords")
    @classmethod
    def _normalize_keywords(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        for item in value:
            text = str(item).strip()[:20]
            if text and text not in cleaned:
                cleaned.append(text)
        return cleaned[:8]

    @field_validator("summary")
    @classmethod
    def _normalize_summary(cls, value: str) -> str:
        return str(value).strip()[:120]

    @field_validator("language")
    @classmethod
    def _normalize_language(cls, value: str) -> str:
        return value if value in {"zh", "en", "mixed", "other"} else "other"


@dataclass(frozen=True)
class TagExtraction:
    tags: ProfileTags
    model: str


def build_outline(
    pages: list[tuple[int, str]],
    *,
    max_chars: int = 6_000,
    excerpt_chars: int = 200,
) -> str:
    """大纲：保留标题层级，每个内容块只取开头一小段，控制 token 成本。"""
    blocks = parse_markdown_pages(pages, table_page_detector=None)
    lines: list[str] = []
    used = 0
    for block in blocks:
        if block.type == BLOCK_HEADING:
            line = "#" * block.level + " " + block.text
        elif block.type == BLOCK_TABLE:
            line = "  [表格] " + block.text.replace("\n", " ")[:excerpt_chars]
        elif block.text:
            line = "  " + block.text.replace("\n", " ")[:excerpt_chars]
        else:
            continue
        if used + len(line) > max_chars:
            break
        lines.append(line)
        used += len(line) + 1
    return "\n".join(lines)


def _user_prompt(
    *,
    filename: str,
    file_type: str,
    physical: dict[str, Any],
    outline: str,
) -> str:
    stats = "、".join(f"{key}={value}" for key, value in physical.items())
    return (
        f"文件名：{filename}\n文件类型：{file_type}\n物理属性：{stats}\n\n"
        f"文档大纲与节选：\n{outline}\n\n"
        "请只输出 JSON 对象。"
    )


async def _extract_tags_async(
    pages: list[tuple[int, str]],
    *,
    filename: str,
    file_type: str,
    physical: dict[str, Any],
    provider: str | None = None,
    model: str | None = None,
) -> TagExtraction:
    settings = get_settings()
    if provider is None or model is None:
        selection = provider_config.default_selection()
        if selection is None:
            raise ProviderNotConfiguredError(
                "尚未配置模型 Provider，无法自动识别文档标签",
                details={"filename": filename},
            )
        provider, model = selection

    outline = build_outline(
        pages,
        max_chars=settings.meta_tagging_max_outline_chars,
    )
    if not outline.strip():
        raise ProviderError("文档没有可用于打标的内容")

    messages: list[dict[str, str]] = [
        {"role": "system", "content": _SYSTEM_PROMPT},
        {
            "role": "user",
            "content": _user_prompt(
                filename=filename,
                file_type=file_type,
                physical=physical,
                outline=outline,
            ),
        },
    ]
    last_error: Exception | None = None
    for attempt in range(2):
        payload = await model_service.complete_json(
            provider,
            model,
            messages,
            temperature=0.0,
            max_tokens=settings.meta_tagging_max_tokens,
        )
        try:
            tags = ProfileTags.model_validate(payload)
            return TagExtraction(tags=tags, model=f"{provider}/{model}")
        except ValidationError as exc:
            last_error = exc
            messages.append(
                {
                    "role": "user",
                    "content": "上一次输出不符合字段要求，请只输出符合 schema 的 JSON。",
                }
            )
    raise ProviderError(
        f"模型返回的标签不符合 schema：{last_error.__class__.__name__}",
        details={"provider": provider, "model": model},
    )


def extract_tags(
    pages: list[tuple[int, str]],
    *,
    filename: str,
    file_type: str,
    physical: dict[str, Any],
    provider: str | None = None,
    model: str | None = None,
) -> TagExtraction:
    """同步入口：供索引 worker 线程与手动刷新接口调用。"""
    return asyncio.run(
        _extract_tags_async(
            pages,
            filename=filename,
            file_type=file_type,
            physical=physical,
            provider=provider,
            model=model,
        )
    )
