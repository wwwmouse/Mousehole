# 模块职责：为 Chat 构建有预算的文件上下文，并收集可引用的文件/页码来源。
# 对外函数：
# - build_file_context(session, task, skill=None, extra_file_ids=None, budget_tokens=...)：同步版本（测试/同步调用）。
# - build_file_context_async(session, task, skill=None, extra_file_ids=None, budget_tokens=..., timeout_seconds=None)：异步版本，解析放线程池。
# 对外类型：
# - ChatFileContext：text/files/citations；files 记录文件状态，citations 提供给回答做页码引用。
"""Budgeted Task file context for chat messages.

Chat is not an Execution: we do not run the full pipeline, but the model must
be able to see the Task's available files (project-inherited / extra) and the
selected Skill's reference assets instead of claiming it cannot read them.
Content is bounded by a chat budget and by a per-file byte cap; the full text
remains available via tools.

Phase 5 H1: the async entry point parses files in a worker thread so a large
document cannot block the event loop / SSE delivery.
"""
from __future__ import annotations

import asyncio
import re
import uuid
from dataclasses import dataclass, field

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.modules.context import service as context_service
from app.modules.context.builder import estimate_tokens
from app.modules.document import service as document_service
from app.modules.file import storage as storage_module
from app.modules.file.models import File
from app.modules.ocr import service as ocr_service
from app.modules.skill import service as skill_service
from app.modules.task.models import Task
from app.shared.exceptions import FileParseError

# File-only slice of the chat input. Full text is used for each file; the old
# per-file 8k character cap was removed. 64k leaves ample room for system
# prompt, history and the answer inside the 200k workspace context budget.
CHAT_FILE_BUDGET_TOKENS = 64_000
# Parsing very large files synchronously would block the chat request.  PDFs
# are often a few MB even when their extracted text is small, so keep the cap
# high enough for normal text PDFs; the token budget still truncates content.
MAX_CHAT_FILE_BYTES = 10 * 1024 * 1024
MAX_CHAT_FILE_MB = MAX_CHAT_FILE_BYTES // (1024 * 1024)

SOURCE_LABELS = {
    "project_inherited": "项目继承",
    "task_added": "额外引用",
    "temporary": "本轮临时",
    "skill_asset": "Skill 资料",
}


@dataclass
class ChatFileContext:
    """注入模型的资料上下文。

    kind 标明来源路径：`rag`（检索片段，带 [S#] 编号）或 `full_text`
    （文件全文 / 页文本，按预算截断）。degraded_reason 非空表示本轮发生了
    降级（例如 RAG 抛错后回退全文），必须透出到 SSE/消息元数据，不能只写日志。
    """

    text: str
    files: list[dict] = field(default_factory=list)
    citations: list[dict] = field(default_factory=list)
    kind: str = "full_text"
    degraded_reason: str | None = None


def _read_excerpt(storage, file_row: File) -> str:
    data = storage.read(file_row.storage_key)
    return document_service.extract_text(file_row.file_type, data)


def _read_text(session: Session, storage, file_row: File) -> str:
    page_text = ocr_service.get_pages_text(session, file_row.id)
    if page_text is not None:
        return page_text
    return _read_excerpt(storage, file_row)


def _collect_entries(
    session: Session,
    task: Task,
    skill=None,
    extra_file_ids: list[str] | None = None,
) -> list[tuple[File, str, str | None]]:
    """Resolve Task files, this turn's temporary files and Skill assets."""
    response = context_service.compute_task_files(session, task)
    entries: list[tuple[File, str, str | None]] = []
    seen: set[str] = set()
    for entry in response.available:
        file_row = session.get(File, entry.file.id)
        if file_row is not None:
            entries.append((file_row, entry.source, None))
            seen.add(str(file_row.id))

    # Temporary files are attached to one chat turn only; they are never part
    # of the Task's persistent context.
    import uuid as _uuid

    for raw_id in extra_file_ids or []:
        try:
            file_id = _uuid.UUID(str(raw_id))
        except (ValueError, AttributeError, TypeError):
            continue
        file_row = session.get(File, file_id)
        if (
            file_row is None
            or file_row.status != "active"
            or not file_row.is_temporary
            or file_row.owner_task_id != task.id
        ):
            continue
        if str(file_row.id) in seen:
            continue
        seen.add(str(file_row.id))
        entries.append((file_row, "temporary", None))

    if skill is not None:
        try:
            skill_id = _uuid.UUID(str(skill.id))
            for link, file_row in skill_service.list_skill_files(session, skill_id):
                entries.append((file_row, "skill_asset", link.path))
        except (ValueError, AttributeError, TypeError):
            pass

    # Newest files first: the model should prefer recently updated material,
    # and the budget is spent on the most recent documents first. Skill assets
    # keep their declared order after task files.
    def _recency(item: tuple[File, str, str | None]) -> str:
        file_row = item[0]
        stamp = getattr(file_row, "updated_at", None) or getattr(
            file_row, "created_at", None
        )
        return stamp.isoformat() if stamp is not None else ""

    task_entries = [item for item in entries if item[1] != "skill_asset"]
    skill_entries = [item for item in entries if item[1] == "skill_asset"]
    task_entries.sort(key=_recency, reverse=True)
    return task_entries + skill_entries


def _render_context(
    entries: list[tuple[File, str, str | None]],
    budget_tokens: int,
    read_text,
    page_file_ids: set[str] | None = None,
) -> ChatFileContext | None:
    if not entries:
        return None
    page_file_ids = page_file_ids or set()

    lines: list[str] = ["## 当前 Task 可用文件与 Skill 资料"]
    lines.append(
        "资料按最近更新时间从新到旧排列；请优先参考最近更新的资料，"
        "除非用户明确指定其他文件。"
    )
    for file_row, source, path in entries:
        label = SOURCE_LABELS.get(source, source)
        display = path or file_row.filename
        stamp = getattr(file_row, "updated_at", None) or getattr(
            file_row, "created_at", None
        )
        when = stamp.strftime("%Y-%m-%d %H:%M") if stamp is not None else ""
        lines.append(
            f"- {display}（{label}，{file_row.file_type}，{file_row.size} bytes"
            f"{'，更新于 ' + when if when else ''}）"
        )

    lines.append("")
    lines.append("## 资料内容节选")
    lines.append(
        "以下内容受预算限制可能被截断；需要完整内容时可调用 read_task_file 工具。"
    )

    used_tokens = 0
    files: list[dict] = []
    citations: list[dict] = []
    for file_row, source, path in entries:
        display = path or file_row.filename
        record = {
            "file_id": str(file_row.id),
            "filename": display,
            "source": source,
            "path": path,
        }
        if (
            file_row.size > MAX_CHAT_FILE_BYTES
            and str(file_row.id) not in page_file_ids
        ):
            record["status"] = "skipped"
            files.append(record)
            lines.append(
                f"### {display}\n"
                f"（文件较大（>{MAX_CHAT_FILE_MB}MB），本次对话未自动展开；"
                "请下载后查看或使用支持大文件的工具）"
            )
            continue
        try:
            text = read_text(file_row)
        except FileParseError as exc:
            record["status"] = "failed"
            files.append(record)
            lines.append(f"### {display}\n（解析失败：{exc.message}）")
            continue
        except Exception:  # noqa: BLE001 - a broken file must not kill chat
            record["status"] = "failed"
            files.append(record)
            lines.append(f"### {display}\n（读取失败，无法加入上下文）")
            continue

        remaining = budget_tokens - used_tokens
        if remaining <= 0:
            record["status"] = "skipped"
            files.append(record)
            lines.append(
                f"### {display}\n"
                "（超出本次对话文件预算，未展开；可调用 read_task_file 读取）"
            )
            continue
        excerpt = text
        truncated = False
        tokens = estimate_tokens(excerpt)
        if tokens > remaining:
            excerpt = excerpt[: max(0, remaining * 4)]
            truncated = True
            tokens = estimate_tokens(excerpt)
        used_tokens += tokens
        record["status"] = "included"
        record["truncated"] = truncated
        files.append(record)
        suffix = (
            "\n（超出本轮文件预算，已截断；可调用 read_task_file 分页读取剩余内容）"
            if truncated
            else ""
        )
        lines.append(f"### {display}{suffix}\n{excerpt}")
        for raw_page in re.findall(r"--- 第 (\d+) 页 ---", excerpt):
            page_no = int(raw_page)
            citation = {
                "file_id": str(file_row.id),
                "filename": display,
                "page_no": page_no,
            }
            if citation not in citations:
                citations.append(citation)

    return ChatFileContext(
        text="\n\n".join(lines),
        files=files,
        citations=citations,
    )


def _extract_unique_file_ids(
    entries: list[tuple[File, str, str | None]],
) -> list[uuid.UUID]:
    file_ids: list[uuid.UUID] = []
    seen: set[str] = set()
    for file_row, _source, _path in entries:
        key = str(file_row.id)
        if key not in seen:
            seen.add(key)
            file_ids.append(file_row.id)
    return file_ids


def _try_rag_context_for_files(
    session: Session,
    file_ids: list[uuid.UUID],
    query: str,
    budget_tokens: int,
    *,
    queries: list[str] | None = None,
) -> tuple[ChatFileContext | None, set[uuid.UUID], str | None]:
    if not file_ids:
        return None, set(), None
    try:
        from app.modules.rag import service as rag_service

        if rag_service.should_use_rag(session, file_ids):
            context = rag_service.build_chat_context(
                session,
                file_ids,
                query,
                budget_tokens=min(
                    budget_tokens,
                    get_settings().rag_context_budget_tokens,
                ),
                queries=queries,
            )
            if context is not None:
                return context, rag_service.indexed_file_ids(session, file_ids), None
            return None, set(), None

        if rag_service.all_files_indexed(session, file_ids):
            context = rag_service.build_full_chunks_context(
                session,
                file_ids,
                budget_tokens=budget_tokens,
            )
            if context is not None:
                return context, set(file_ids), None
            return None, set(), None

        return None, set(), None
    except Exception as exc:  # noqa: BLE001 - RAG 失败应回退到全文，不阻断聊天
        import logging

        logging.getLogger("mousehole.rag").exception(
            "chat RAG context failed; falling back to full text"
        )
        return None, set(), f"RAG 检索失败（{exc.__class__.__name__}），已回退全文"


def _try_rag_context_in_thread(
    session_factory: sessionmaker[Session],
    file_ids: list[uuid.UUID],
    query: str,
    budget_tokens: int,
    *,
    queries: list[str] | None = None,
) -> tuple[ChatFileContext | None, set[uuid.UUID], str | None]:
    """Run synchronous RAG retrieval in a worker thread with its own DB Session."""
    with session_factory() as worker_session:
        return _try_rag_context_for_files(
            worker_session,
            file_ids,
            query,
            budget_tokens,
            queries=queries,
        )


def _try_rag_context(
    session: Session,
    entries: list[tuple[File, str, str | None]],
    query: str,
    budget_tokens: int,
    *,
    queries: list[str] | None = None,
) -> tuple[ChatFileContext | None, set[uuid.UUID], str | None]:
    """优先使用已索引分片，返回 (上下文, 已索引文件 ID 集合, 降级原因)。

    - 没有可用文件、或已索引块未到 `rag_min_chunks`：按设计走全文，原因为 None；
    - RAG 链路抛错：返回 None + 降级原因，调用方必须把它透出，不能假装成功。
    """
    return _try_rag_context_for_files(
        session,
        _extract_unique_file_ids(entries),
        query,
        budget_tokens,
        queries=queries,
    )


def _unindexed_priority(item: tuple[File, str, str | None]) -> int:
    source = item[1]
    if source == "temporary":
        return 0
    if source == "skill_asset":
        return 1
    return 2


def _next_source_index(citations: list[dict]) -> int:
    max_index = 0
    for item in citations:
        raw = str(item.get("source_id") or "")
        match = re.fullmatch(r"S(\d+)", raw, re.IGNORECASE)
        if match:
            max_index = max(max_index, int(match.group(1)))
    return max_index + 1


def _append_degraded_reason(existing: str | None, note: str) -> str:
    if not existing:
        return note
    if note in existing:
        return existing
    return f"{existing}；{note}"


def _select_unindexed_entries(
    entries: list[tuple[File, str, str | None]],
    indexed_ids: set[uuid.UUID],
) -> list[tuple[File, str, str | None]]:
    unindexed = [item for item in entries if item[0].id not in indexed_ids]
    if not unindexed:
        return []
    return sorted(unindexed, key=_unindexed_priority)


def _append_unindexed_entries(
    rag_context: ChatFileContext,
    unindexed_entries: list[tuple[File, str, str | None]],
    budget_tokens: int,
    read_text,
    page_file_ids: set[str] | None = None,
) -> ChatFileContext:
    """Append unindexed temporary/skill/project files to an existing RAG context."""
    if not unindexed_entries:
        return rag_context

    page_file_ids = page_file_ids or set()
    remaining_budget = max(0, budget_tokens - estimate_tokens(rag_context.text))
    next_index = _next_source_index(rag_context.citations)

    section_lines: list[str] = [
        "## 未索引的补充资料（本轮临时附件 / Skill 资料 / 待索引文件）",
        "以下资料尚未建立知识库索引，已按原文附入并延续 [S#] 编号，可直接与上方检索片段一起引用。",
    ]

    for file_row, source, path in unindexed_entries:
        display = path or file_row.filename
        label = SOURCE_LABELS.get(source, source)
        record: dict = {
            "file_id": str(file_row.id),
            "filename": display,
            "source": source,
            "path": path,
        }
        if (
            file_row.size > MAX_CHAT_FILE_BYTES
            and str(file_row.id) not in page_file_ids
        ):
            record["status"] = "skipped"
            record["reason"] = "too_large"
            rag_context.files.append(record)
            section_lines.append(
                f"### {display}（{label}，未索引）\n"
                f"（文件较大（>{MAX_CHAT_FILE_MB}MB）且尚未建立知识库索引，本次对话未自动展开；"
                "可调用 read_task_file 工具读取或先在资料库建立索引）"
            )
            rag_context.degraded_reason = _append_degraded_reason(
                rag_context.degraded_reason,
                f"未索引文件 {display} 超过 {MAX_CHAT_FILE_MB}MB，未自动展开",
            )
            continue

        try:
            text = read_text(file_row)
        except FileParseError as exc:
            record["status"] = "failed"
            rag_context.files.append(record)
            section_lines.append(
                f"### {display}（{label}，未索引）\n（解析失败：{exc.message}）"
            )
            rag_context.degraded_reason = _append_degraded_reason(
                rag_context.degraded_reason,
                f"未索引文件 {display} 解析失败：{exc.message}",
            )
            continue
        except Exception:  # noqa: BLE001 - a broken file must not kill chat
            record["status"] = "failed"
            rag_context.files.append(record)
            section_lines.append(
                f"### {display}（{label}，未索引）\n（读取失败，无法加入上下文）"
            )
            rag_context.degraded_reason = _append_degraded_reason(
                rag_context.degraded_reason,
                f"未索引文件 {display} 读取失败，未加入上下文",
            )
            continue

        if remaining_budget <= 0:
            record["status"] = "skipped"
            record["reason"] = "budget_exceeded"
            rag_context.files.append(record)
            section_lines.append(
                f"### {display}（{label}，未索引）\n"
                "（超出本次对话文件预算，未展开；可调用 read_task_file 读取）"
            )
            rag_context.degraded_reason = _append_degraded_reason(
                rag_context.degraded_reason,
                f"未索引文件 {display} 超出本轮上下文预算，未展开",
            )
            continue

        excerpt = text
        truncated = False
        if estimate_tokens(excerpt) > remaining_budget:
            excerpt = excerpt[: max(0, remaining_budget * 4)]
            truncated = True

        source_id = f"S{next_index}"
        next_index += 1
        suffix = (
            "\n（超出本轮文件预算，已截断；可调用 read_task_file 分页读取剩余内容）"
            if truncated
            else ""
        )
        block = f"[{source_id}] {display}（{label}，未索引）{suffix}\n{excerpt}"
        section_lines.append(block)

        page_numbers = [
            int(raw_page)
            for raw_page in dict.fromkeys(
                re.findall(r"--- 第 (\d+) 页 ---", excerpt)
            )
        ]
        if page_numbers:
            rag_context.citations.append(
                {
                    "source_id": source_id,
                    "file_id": str(file_row.id),
                    "filename": display,
                    "page_no": page_numbers[0],
                }
            )
            for page_no in page_numbers[1:]:
                page_citation = {
                    "file_id": str(file_row.id),
                    "filename": display,
                    "page_no": page_no,
                }
                if page_citation not in rag_context.citations:
                    rag_context.citations.append(page_citation)
        else:
            rag_context.citations.append(
                {
                    "source_id": source_id,
                    "file_id": str(file_row.id),
                    "filename": display,
                    "page_no": 1,
                }
            )

        record["status"] = "included"
        record["truncated"] = truncated
        rag_context.files.append(record)
        remaining_budget = max(0, remaining_budget - estimate_tokens(block))

    rag_context.text = rag_context.text + "\n\n" + "\n\n".join(section_lines)
    return rag_context


def build_file_context(
    session: Session,
    task: Task,
    skill=None,
    extra_file_ids: list[str] | None = None,
    budget_tokens: int = CHAT_FILE_BUDGET_TOKENS,
    *,
    query: str | None = None,
    retrieval_queries: list[str] | None = None,
) -> ChatFileContext | None:
    """Synchronous variant (tests, non-async callers)."""
    entries = _collect_entries(session, task, skill, extra_file_ids)
    degraded_reason: str | None = None
    storage = storage_module.get_storage()
    if query:
        rag_context, indexed_ids, degraded_reason = _try_rag_context(
            session,
            entries,
            query,
            budget_tokens,
            queries=retrieval_queries,
        )
        if rag_context is not None:
            unindexed = _select_unindexed_entries(entries, indexed_ids)
            if unindexed:
                page_file_ids = {
                    str(file_row.id)
                    for file_row, _source, _path in unindexed
                    if ocr_service.get_pages_text(session, file_row.id)
                    is not None
                }
                _append_unindexed_entries(
                    rag_context,
                    unindexed,
                    budget_tokens,
                    lambda file_row: _read_text(session, storage, file_row),
                    page_file_ids,
                )
            return rag_context
    page_file_ids = {
        str(file_row.id)
        for file_row, _source, _path in entries
        if ocr_service.get_pages_text(session, file_row.id) is not None
    }
    context = _render_context(
        entries,
        budget_tokens,
        lambda file_row: _read_text(session, storage, file_row),
        page_file_ids,
    )
    if context is not None and degraded_reason:
        context.degraded_reason = degraded_reason
    return context


async def _read_raw_async(storage, file_row: File, timeout_seconds: float) -> str:
    try:
        return await asyncio.wait_for(
            asyncio.to_thread(_read_excerpt, storage, file_row),
            timeout=timeout_seconds,
        )
    except TimeoutError as exc:
        raise FileParseError(f"解析超时（超过 {timeout_seconds:g}s）") from exc


async def _preload_entries_async(
    session: Session,
    storage,
    entries: list[tuple[File, str, str | None]],
    timeout: float,
) -> tuple[dict[str, str | Exception], set[str]]:
    parsed: dict[str, str | Exception] = {}
    page_file_ids: set[str] = set()
    for file_row, _source, _path in entries:
        key = str(file_row.id)
        if key in parsed:
            continue
        page_text = ocr_service.get_pages_text(session, file_row.id)
        if page_text is not None:
            parsed[key] = page_text
            page_file_ids.add(key)
            continue
        if file_row.size > MAX_CHAT_FILE_BYTES:
            continue  # render marks it skipped without reading
        try:
            parsed[key] = await _read_raw_async(storage, file_row, timeout)
        except Exception as exc:  # noqa: BLE001 - re-raised during render
            parsed[key] = exc
    return parsed, page_file_ids


async def build_file_context_async(
    session: Session,
    task: Task,
    skill=None,
    extra_file_ids: list[str] | None = None,
    budget_tokens: int = CHAT_FILE_BUDGET_TOKENS,
    timeout_seconds: float | None = None,
    *,
    query: str | None = None,
    retrieval_queries: list[str] | None = None,
    session_factory: sessionmaker[Session] | None = None,
) -> ChatFileContext | None:
    """Async variant: RAG retrieval and raw file parsing both run off the event loop."""
    timeout = float(
        timeout_seconds
        if timeout_seconds is not None
        else get_settings().parse_timeout_seconds
    )
    entries = _collect_entries(session, task, skill, extra_file_ids)
    degraded_reason: str | None = None
    storage = storage_module.get_storage()
    if query:
        file_ids = _extract_unique_file_ids(entries)
        if file_ids:
            if session_factory is not None:
                rag_context, indexed_ids, degraded_reason = (
                    await asyncio.to_thread(
                        _try_rag_context_in_thread,
                        session_factory,
                        file_ids,
                        query,
                        budget_tokens,
                        queries=retrieval_queries,
                    )
                )
            else:
                rag_context, indexed_ids, degraded_reason = (
                    _try_rag_context_for_files(
                        session,
                        file_ids,
                        query,
                        budget_tokens,
                        queries=retrieval_queries,
                    )
                )
            if rag_context is not None:
                unindexed = _select_unindexed_entries(entries, indexed_ids)
                if unindexed:
                    parsed_unindexed, page_file_ids = (
                        await _preload_entries_async(
                            session, storage, unindexed, timeout
                        )
                    )

                    def _read_unindexed(file_row: File) -> str:
                        value = parsed_unindexed.get(str(file_row.id))
                        if value is None:
                            raise FileParseError("读取失败")
                        if isinstance(value, Exception):
                            raise value
                        return value

                    _append_unindexed_entries(
                        rag_context,
                        unindexed,
                        budget_tokens,
                        _read_unindexed,
                        page_file_ids,
                    )
                return rag_context

    parsed, page_file_ids = await _preload_entries_async(
        session, storage, entries, timeout
    )

    def _read(file_row: File) -> str:
        value = parsed.get(str(file_row.id))
        if value is None:
            raise FileParseError("读取失败")
        if isinstance(value, Exception):
            raise value
        return value

    context = _render_context(
        entries, budget_tokens, _read, page_file_ids
    )
    if context is not None and degraded_reason:
        context.degraded_reason = degraded_reason
    return context
