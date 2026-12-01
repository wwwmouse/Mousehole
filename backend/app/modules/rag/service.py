# 模块职责：知识库索引流水线：页面准备 → Markdown 归一 → 分块 → 嵌入 → 打标。
# 对外函数：
# - start_job(session, file_id)：创建排队任务（不再要求先有页文本）。
# - latest_job / active_jobs / retry_job / cancel_job：任务查询与人工干预。
# - run_job(job_id, *, client, session_factory, worker_id)：执行一次任务。
# - should_use_rag / build_chat_context / build_execution_context：召回入口。
# - invalidate_file / recover_interrupted：页文本更新与重启恢复。
# 约定：
# - 状态只能通过 rag/queue.py 流转；本模块负责阶段编排与失败分类；
# - 失败/取消只删除 auto 切片，人工切片与 QA 补丁永久保留；
# - 打标失败不影响索引成功，但必须落库 meta_status/meta_error。
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.infrastructure.database.session import get_session_factory
from app.modules.file import profile_service
from app.modules.file import service as file_service
from app.modules.ocr import service as ocr_service
from app.modules.rag import queue, repository
from app.modules.rag.embeddings import EmbeddingClient
from app.modules.rag.models import IndexJob
from app.modules.rag.structure_chunker import split_markdown
from app.shared.exceptions import (
    ConflictError,
    FileParseError,
    NotFoundError,
    ProviderError,
    ProviderNotConfiguredError,
    UnprocessableError,
    UnsupportedFileTypeError,
)

logger = logging.getLogger("mousehole.rag")

_BATCH_SIZE = 16


class JobCancelled(Exception):
    """任务在检查点发现取消标记；由 run_job 统一收尾。"""


# ---------------------------------------------------------------------------
# 任务入口与查询
# ---------------------------------------------------------------------------


def start_job(session: Session, file_id: uuid.UUID) -> IndexJob:
    """为文件创建排队任务；页面准备、分块、嵌入都由 worker 完成。"""
    file_row = file_service.get_file(session, file_id)
    job = queue.enqueue(
        session,
        file_id=file_row.id,
        embedding_model=get_settings().rag_embedding_model,
    )
    logger.info("knowledge job %s queued for file %s", job.id, file_row.id)
    return job


def latest_job(session: Session, file_id: uuid.UUID) -> IndexJob | None:
    file_service.get_file(session, file_id)
    return repository.latest_job(session, file_id)


def active_jobs(session: Session) -> list[IndexJob]:
    """浮窗进度：所有排队/运行中的任务。"""
    return repository.list_active_jobs(session)


def retry_job(session: Session, file_id: uuid.UUID) -> IndexJob:
    file_service.get_file(session, file_id)
    job = repository.latest_job(session, file_id)
    if job is None:
        raise NotFoundError(
            "该文件还没有索引任务", details={"file_id": str(file_id)}
        )
    return queue.retry(session, job)


def cancel_job(session: Session, file_id: uuid.UUID) -> IndexJob:
    file_service.get_file(session, file_id)
    job = repository.active_job(session, file_id)
    if job is None:
        raise ConflictError(
            "该文件没有排队或运行中的索引任务",
            details={"file_id": str(file_id)},
        )
    return queue.request_cancel(session, job)


# ---------------------------------------------------------------------------
# 召回
# ---------------------------------------------------------------------------


def should_use_rag(
    session: Session, file_ids: list[uuid.UUID]
) -> bool:
    """索引块足够多时才优先走 RAG；小文档继续全文。"""
    if not file_ids:
        return False
    return repository.chunk_count(session, file_ids) >= (
        get_settings().rag_min_chunks
    )


def build_chat_context(
    session: Session,
    file_ids: list[uuid.UUID],
    query: str,
    *,
    budget_tokens: int | None = None,
    client=None,
    **kwargs,
):
    from app.modules.rag.context import build_chat_context as _build

    return _build(
        session,
        file_ids,
        query,
        budget_tokens=budget_tokens,
        client=client,
        **kwargs,
    )


def build_execution_context(
    session: Session,
    task,
    *,
    query: str | None = None,
):
    """Execution 复用同一套 RAG；没有索引时返回 None 走原 Pipeline。"""
    from app.modules.context import service as context_service

    response = context_service.compute_task_files(session, task)
    file_ids = [entry.file.id for entry in response.available]
    if not file_ids or not should_use_rag(session, file_ids):
        return None
    text = query or "\n".join(
        item
        for item in (task.title, task.description or "")
        if item
    )
    if not text.strip():
        return None
    return build_chat_context(
        session,
        file_ids,
        text,
        budget_tokens=get_settings().rag_context_budget_tokens,
    )


# ---------------------------------------------------------------------------
# 执行
# ---------------------------------------------------------------------------


def run_job(
    job_id: uuid.UUID,
    *,
    client=None,
    session_factory: sessionmaker[Session] | None = None,
    worker_id: str | None = None,
) -> None:
    """执行一次索引任务。

    两种调用方式：
    - worker 调用：任务必须已被该 worker 领取（status=running 且 locked_by 匹配）；
    - 测试/脚本调用：pending 任务会在这里被就地置为 running。
    """
    factory = session_factory or get_session_factory()
    with factory() as session:
        job = repository.get_job(session, job_id)
        if job is None:
            raise NotFoundError(
                "索引任务不存在", details={"job_id": str(job_id)}
            )
        if worker_id is None:
            if job.status not in ("pending", "running"):
                return
            if job.status == "pending":
                queue.mark_running_inline(session, job)
                session.commit()
                session.refresh(job)
        elif job.status != "running" or job.locked_by != worker_id:
            return

        owns_client = False
        try:
            if client is None:
                client = EmbeddingClient()
                owns_client = True
            _run_stages(
                session,
                job,
                factory,
                client=client,
                worker_id=worker_id,
            )
        except JobCancelled:
            repository.delete_auto_chunks(session, job.file_id)
            queue.cancel(session, job)
            session.commit()
            logger.info("knowledge job %s cancelled", job_id)
        except Exception as exc:  # noqa: BLE001 - 失败必须落库并清理半成品
            session.rollback()
            code = _failure_code(job.stage, exc)
            message = getattr(exc, "message", None) or (
                f"{exc.__class__.__name__}: {exc}"
            )
            try:
                fresh = repository.get_job(session, job_id)
                if fresh is not None:
                    repository.delete_auto_chunks(session, fresh.file_id)
                    queue.fail(
                        session, fresh, code=code, message=str(message)
                    )
                    session.commit()
            except Exception:  # noqa: BLE001
                session.rollback()
                logger.exception(
                    "failed to mark knowledge job %s failed", job_id
                )
            logger.warning(
                "knowledge job %s failed (%s): %s", job_id, code, message
            )
        finally:
            if owns_client and client is not None:
                client.close()


def _run_stages(
    session: Session,
    job: IndexJob,
    factory: sessionmaker[Session],
    *,
    client,
    worker_id: str | None,
) -> None:
    """阶段编排；每步都更新 stage/心跳，便于前端展示进度。"""
    file_row = file_service.get_file(session, job.file_id)
    pages = _collect_pages(session, job, file_row, factory, worker_id)
    text = "\n\n".join(page_text for _, page_text in pages)
    if not text.strip():
        raise UnprocessableError("文档没有可索引的文本")

    profile_service.record_physical(
        session, file_row.id, text, page_count=len(pages)
    )
    session.commit()
    if _cancel_requested(session, job):
        raise JobCancelled()

    queue.set_stage(session, job, queue.STAGE_CHUNK, worker_id)
    settings = get_settings()
    target = settings.rag_chunk_target_chars
    chunks = split_markdown(
        pages,
        target=target,
        min_chars=settings.rag_chunk_min_chars,
        hard_cap=max(target, settings.rag_atomic_hard_cap_chars),
        overlap=settings.rag_chunk_fallback_overlap,
        table_page_target=settings.rag_table_page_chunk_chars,
    )
    if not chunks:
        raise UnprocessableError("文档没有可索引的分片")

    repository.delete_auto_chunks(session, job.file_id)
    stored = []
    for chunk in chunks:
        stored.append(
            repository.add_chunk(
                session,
                file_id=job.file_id,
                chunk_index=chunk.chunk_index,
                page_start=chunk.page_start,
                page_end=chunk.page_end,
                text=chunk.text,
                char_count=chunk.char_count,
                content_hash=chunk.content_hash,
                heading_path=chunk.heading_path,
                block_type=chunk.block_type,
                chunk_kind="auto",
                is_manual=False,
            )
        )
    job.total_chunks = len(chunks)
    job.processed_chunks = 0
    session.commit()
    if _cancel_requested(session, job):
        raise JobCancelled()

    queue.set_stage(session, job, queue.STAGE_EMBED, worker_id)
    _embed(session, job, stored, client, worker_id)
    if _cancel_requested(session, job):
        raise JobCancelled()

    queue.set_stage(session, job, queue.STAGE_TAG, worker_id)
    _tag_profile(session, file_row, pages)
    queue.complete(session, job)
    session.commit()


def _collect_pages(
    session: Session,
    job: IndexJob,
    file_row,
    factory: sessionmaker[Session],
    worker_id: str | None,
) -> list[tuple[int, str]]:
    """取得可索引文本；PDF 缺页文本时先跑页面准备（含 OCR 分流进度）。"""
    if file_row.file_type != "pdf":
        queue.set_stage(session, job, queue.STAGE_NORMALIZE, worker_id)
        return profile_service.load_pages(session, file_row)

    existing = ocr_service.list_all_pages(session, file_row.id)
    if existing:
        _apply_page_stats(session, job, existing)
        queue.set_stage(session, job, queue.STAGE_NORMALIZE, worker_id)
        return [(page.page_no, page.text) for page in existing]

    queue.set_stage(session, job, queue.STAGE_PREPARE_PAGES, worker_id)

    def _progress(payload: dict) -> None:
        _write_page_progress(factory, job.id, payload)

    ocr_service.prepare_file(
        session,
        file_row,
        session_factory=factory,
        progress=_progress,
    )
    session.expire_all()
    prepared = ocr_service.list_all_pages(session, job.file_id)
    _apply_page_stats(session, job, prepared)
    queue.set_stage(session, job, queue.STAGE_NORMALIZE, worker_id)
    return [(page.page_no, page.text) for page in prepared]


def _apply_page_stats(session: Session, job: IndexJob, pages: list) -> None:
    """把最终页数与 text/ocr 分流统计写进任务，供完成后统一展示。"""
    job.total_pages = len(pages)
    job.processed_pages = len(pages)
    job.native_pages = sum(
        1 for page in pages if page.text_source == "native"
    )
    job.ocr_pages = sum(1 for page in pages if page.text_source == "ocr")
    job.current_page = None
    job.current_route = None
    session.commit()


def _write_page_progress(
    factory: sessionmaker[Session], job_id: uuid.UUID, payload: dict
) -> None:
    """把 OCR 页级进度镜像到知识库任务上（独立会话，避免与主事务互相影响）。"""
    try:
        with factory() as progress_session:
            job = repository.get_job(progress_session, job_id)
            if job is None:
                return
            job.total_pages = int(payload.get("total") or 0)
            job.processed_pages = int(payload.get("processed") or 0)
            job.current_page = payload.get("current_page")
            job.current_route = payload.get("route")
            job.native_pages = int(payload.get("native") or 0)
            job.ocr_pages = int(payload.get("ocr") or 0)
            job.failed_pages = int(payload.get("failed") or 0)
            job.heartbeat_at = datetime.now(timezone.utc)
            progress_session.commit()
    except Exception:  # noqa: BLE001 - 进度写入失败不能中断页面准备
        logger.exception("failed to persist page progress for job %s", job_id)


def _embed(
    session: Session,
    job: IndexJob,
    stored: list,
    client,
    worker_id: str | None,
) -> None:
    for start in range(0, len(stored), _BATCH_SIZE):
        if _cancel_requested(session, job):
            raise JobCancelled()
        batch = stored[start : start + _BATCH_SIZE]
        vectors = client.embed_texts([item.text for item in batch])
        if len(vectors) != len(batch):
            raise UnprocessableError(
                "Embedding 返回数量与分片数量不一致",
                details={"expected": len(batch), "actual": len(vectors)},
            )
        for chunk_row, vector in zip(batch, vectors):
            repository.add_embedding(
                session,
                chunk_id=chunk_row.id,
                model=job.embedding_model,
                vector=vector,
            )
        job.processed_chunks = start + len(batch)
        queue.heartbeat(session, job, worker_id)
        session.commit()


def _cancel_requested(session: Session, job: IndexJob) -> bool:
    """从数据库重新读取取消标记（API 在另一个事务里写入）。"""
    session.refresh(job)
    return bool(job.cancel_requested)


def _failure_code(stage: str, exc: Exception) -> str:
    if isinstance(exc, UnsupportedFileTypeError):
        return "unsupported_format"
    if isinstance(exc, FileParseError):
        return "parse_error"
    if stage == queue.STAGE_PREPARE_PAGES:
        if isinstance(exc, ProviderError):
            return "ocr_unavailable"
        return "ocr_failed"
    if stage == queue.STAGE_EMBED:
        return "embedding_failed"
    if isinstance(exc, UnprocessableError):
        return "parse_error"
    return "internal_error"


def _tag_profile(
    session: Session, file_row, pages: list[tuple[int, str]]
) -> None:
    """索引完成后抽取文档标签；未配置模型或调用失败都显式落库。"""
    from app.modules.rag import tagging

    text = "\n\n".join(page_text for _, page_text in pages)
    metrics = profile_service.compute_physical(text, page_count=len(pages))
    profile_service.record_physical(
        session, file_row.id, text, page_count=len(pages)
    )
    try:
        extraction = tagging.extract_tags(
            pages,
            filename=file_row.filename,
            file_type=file_row.file_type,
            physical=metrics.as_dict(),
        )
    except ProviderNotConfiguredError:
        profile_service.mark_meta(
            session,
            file_row.id,
            "skipped",
            error="未配置模型 Provider，暂未自动识别标签",
        )
        return
    except Exception as exc:  # noqa: BLE001 - 标签失败不能拖垮索引
        message = str(getattr(exc, "message", exc))[:4000]
        profile_service.mark_meta(
            session, file_row.id, "failed", error=message
        )
        logger.warning(
            "profile tagging failed for file %s: %s",
            file_row.id,
            exc.__class__.__name__,
        )
        return
    profile_service.apply_extracted(
        session, file_row.id, extraction.tags, extraction.model
    )


def recover_interrupted(session: Session) -> int:
    """启动恢复：running 任务重新排队或标记 worker_lost。"""
    return queue.recover_running(
        session, max_attempts=get_settings().rag_job_max_attempts
    )


def invalidate_file(session: Session, file_id: uuid.UUID) -> None:
    """页文本更新：删除自动切片（保留人工/QA）并让旧任务失效。"""
    repository.delete_auto_chunks(session, file_id)
    repository.mark_file_jobs_stale(
        session, file_id, "页文本已更新，请重新建立索引"
    )
    session.commit()
