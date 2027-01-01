# 模块职责：知识库索引流水线：页面准备 → Markdown 归一 → 分块 → 嵌入。
# 对外函数：
# - start_job(session, file_id)：创建排队任务（不再要求先有页文本）。
# - latest_job / active_jobs / retry_job / cancel_job：任务查询与人工干预。
# - run_job(job_id, *, client, session_factory, worker_id)：执行一次任务。
# - should_use_rag / build_chat_context / search_library：召回入口。
# - invalidate_file / recover_interrupted：页文本更新与重启恢复。
# 约定：
# - 状态只能通过 rag/queue.py 流转；本模块负责阶段编排与失败分类；
# - 失败/取消只删除 auto 切片，人工切片与 QA 补丁永久保留。
from __future__ import annotations

import logging
import threading
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.infrastructure.database.session import get_session_factory
from app.modules.file import service as file_service
from app.modules.ocr import service as ocr_service
from app.modules.rag import queue, repository
from app.modules.rag.embeddings import EmbeddingClient, EmbeddingConfig
from app.modules.rag.models import IndexJob
from app.modules.rag.structure_chunker import split_markdown
from app.shared.exceptions import (
    ConflictError,
    FileParseError,
    NotFoundError,
    ProviderError,
    UnprocessableError,
    UnsupportedFileTypeError,
)

logger = logging.getLogger("mousehole.rag")

_BATCH_SIZE = 16
_HEARTBEAT_KEEPALIVE_SECONDS = 20.0


class JobCancelled(Exception):
    """任务在检查点发现取消标记；由 run_job 统一收尾。"""


def _owns_lease(job: IndexJob, worker_id: str | None) -> bool:
    """检查当前 Worker 是否仍持有该任务租约，避免失租后误删新 Worker 分片。"""
    if worker_id is None:
        return True
    return job.status == "running" and job.locked_by == worker_id


def _check_cancel(factory: sessionmaker[Session], job_id: uuid.UUID) -> bool:
    """通过独立短会话读取协作式取消标记。"""
    try:
        with factory() as probe:
            job = repository.get_job(probe, job_id)
            return bool(job and job.cancel_requested)
    except Exception:  # noqa: BLE001 - 查询失败不能中断当前步骤
        return False


class _HeartbeatKeepalive:
    """长耗时单步（如单页 VLM OCR / 大批量 Embedding）期间定时续期心跳。"""

    def __init__(
        self,
        factory: sessionmaker[Session],
        job_id: uuid.UUID,
        worker_id: str | None,
        interval: float = _HEARTBEAT_KEEPALIVE_SECONDS,
    ) -> None:
        self._factory = factory
        self._job_id = job_id
        self._worker_id = worker_id
        self._interval = interval
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def __enter__(self) -> _HeartbeatKeepalive:
        if self._worker_id is not None:
            self._thread = threading.Thread(
                target=self._run,
                name=f"rag-keepalive-{self._job_id}",
                daemon=True,
            )
            self._thread.start()
        return self

    def __exit__(self, *args: object) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=1.0)

    def _run(self) -> None:
        while not self._stop.wait(self._interval):
            try:
                with self._factory() as probe:
                    job = repository.get_job(probe, self._job_id)
                    if job is None or not _owns_lease(job, self._worker_id):
                        return
                    queue.heartbeat(probe, job, self._worker_id)
                    probe.commit()
            except ConflictError:
                return
            except Exception:  # noqa: BLE001 - 续期失败由下次重试或 reaper 兜底
                logger.debug(
                    "heartbeat keepalive skipped for job %s",
                    self._job_id,
                    exc_info=True,
                )


# ---------------------------------------------------------------------------
# 任务入口与查询
# ---------------------------------------------------------------------------


def start_job(
    session: Session,
    file_id: uuid.UUID,
    *,
    reparse: bool = False,
) -> IndexJob:
    """为文件创建排队任务；页面准备、分块、嵌入都由 worker 完成。"""
    file_row = file_service.get_file(session, file_id)
    if reparse and file_row.file_type == "pdf":
        active = repository.active_job(session, file_row.id)
        if active is not None:
            raise ConflictError(
                "该文件已有排队或运行中的索引任务",
                details={"job_id": str(active.id), "status": active.status},
            )
        ocr_service.clear_pages(session, file_row.id)
    job = queue.enqueue(
        session,
        file_id=file_row.id,
        embedding_model=EmbeddingConfig.from_settings().model,
    )
    logger.info("knowledge job %s queued for file %s (reparse=%s)", job.id, file_row.id, reparse)
    return job


def latest_job(session: Session, file_id: uuid.UUID) -> IndexJob | None:
    file_service.get_file(session, file_id)
    return repository.latest_job(session, file_id)


def active_job(session: Session, file_id: uuid.UUID) -> IndexJob | None:
    """该文件当前排队/运行中的索引任务；供 OCR 等跨模块协调入口使用。"""
    file_service.get_file(session, file_id)
    return repository.active_job(session, file_id)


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


def indexed_file_ids(
    session: Session, file_ids: list[uuid.UUID]
) -> set[uuid.UUID]:
    """Return the subset of file_ids that already have at least one chunk."""
    unique = list(dict.fromkeys(file_ids))
    if not unique:
        return set()
    return set(repository.indexed_file_ids(session, unique))


def all_files_indexed(
    session: Session, file_ids: list[uuid.UUID]
) -> bool:
    """当所有可用文件都已生成切片时返回 True，供小文档全量切片注入使用。"""
    unique = {fid for fid in file_ids}
    if not unique:
        return False
    return len(indexed_file_ids(session, list(unique))) == len(unique)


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


def build_full_chunks_context(
    session: Session,
    file_ids: list[uuid.UUID],
    *,
    budget_tokens: int | None = None,
):
    from app.modules.rag.context import build_full_chunks_context as _build

    return _build(
        session,
        file_ids,
        budget_tokens=budget_tokens,
    )


# ---------------------------------------------------------------------------
# 全局资料库快查（免建 Task）
# ---------------------------------------------------------------------------


def search_library(
    session: Session,
    query: str,
    *,
    limit: int = 12,
    file_ids: list[uuid.UUID] | None = None,
) -> dict:
    """跨全库已索引文件检索；Embedding 不可用时自动降级纯词法检索并显式告知。"""
    from app.modules.file.models import File
    from app.modules.rag.query import build_retrieval_queries
    from app.modules.rag.retriever import retrieve_lexical, retrieve_many

    clean_query = query.strip()
    if not clean_query:
        return {
            "query": "",
            "mode": "hybrid",
            "degraded_reason": None,
            "total": 0,
            "items": [],
        }

    if file_ids:
        target_ids = list(
            session.scalars(
                select(File.id).where(
                    File.id.in_(list(file_ids)),
                    File.status == "active",
                    File.is_temporary.is_(False),
                    File.owner_task_id.is_(None),
                    File.owner_project_id.is_(None),
                )
            ).all()
        )
    else:
        target_ids = repository.list_all_indexed_file_ids(session)
    if not target_ids:
        return {
            "query": clean_query,
            "mode": "hybrid",
            "degraded_reason": None,
            "total": 0,
            "items": [],
        }

    settings = get_settings()
    queries = build_retrieval_queries(clean_query, [])
    mode = "hybrid"
    degraded_reason: str | None = None
    try:
        candidates = retrieve_many(
            session,
            target_ids,
            queries,
            top_k=max(1, min(limit, 50)),
            rrf_k=settings.rag_rrf_k,
        )
        if not candidates:
            candidates = retrieve_lexical(
                session,
                target_ids,
                queries,
                top_k=max(1, min(limit, 50)),
            )
            if candidates:
                mode = "lexical_fallback"
                degraded_reason = "当前向量模型与已有索引不匹配，已降级为词法检索"
    except ProviderError as exc:
        mode = "lexical_fallback"
        degraded_reason = f"Embedding 服务暂不可用（{exc.message}），已降级为词法检索"
        candidates = retrieve_lexical(
            session,
            target_ids,
            queries,
            top_k=max(1, min(limit, 50)),
        )

    unique_fids = list({item.chunk.file_id for item in candidates})
    file_map: dict[uuid.UUID, File] = {}
    if unique_fids:
        rows = session.scalars(select(File).where(File.id.in_(unique_fids))).all()
        file_map = {row.id: row for row in rows}

    items: list[dict] = []
    for item in candidates:
        chunk = item.chunk
        file_row = file_map.get(chunk.file_id)
        if file_row is None:
            continue
        score = item.rrf_score if mode == "hybrid" else item.keyword_score
        items.append(
            {
                "chunk_id": str(chunk.id),
                "file_id": str(chunk.file_id),
                "filename": file_row.filename,
                "file_type": file_row.file_type,
                "page_start": chunk.page_start,
                "page_end": chunk.page_end,
                "heading_path": chunk.heading_path,
                "block_type": chunk.block_type,
                "chunk_kind": chunk.chunk_kind,
                "snippet": chunk.text[:320],
                "score": round(float(score), 4),
                "vector_score": round(float(item.vector_score), 4),
                "keyword_score": round(float(item.keyword_score), 4),
            }
        )
    return {
        "query": clean_query,
        "mode": mode,
        "degraded_reason": degraded_reason,
        "total": len(items),
        "items": items,
    }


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
                if job.embedding_model != client.config.model:
                    queue.update_progress(
                        session,
                        job,
                        worker_id=worker_id,
                        embedding_model=client.config.model,
                    )
            with _HeartbeatKeepalive(factory, job.id, worker_id):
                _run_stages(
                    session,
                    job,
                    factory,
                    client=client,
                    worker_id=worker_id,
                )
        except JobCancelled:
            session.rollback()
            fresh = repository.get_job(session, job_id)
            if fresh is not None and _owns_lease(fresh, worker_id):
                repository.delete_auto_chunks(session, fresh.file_id)
                queue.cancel(session, fresh)
                session.commit()
                logger.info("knowledge job %s cancelled", job_id)
            else:
                logger.warning(
                    "knowledge job %s lease lost on cancel (worker=%s); skipping cleanup",
                    job_id,
                    worker_id,
                )
        except Exception as exc:  # noqa: BLE001 - 失败必须落库并清理半成品
            session.rollback()
            code = _failure_code(job.stage, exc)
            message = getattr(exc, "message", None) or (
                f"{exc.__class__.__name__}: {exc}"
            )
            try:
                fresh = repository.get_job(session, job_id)
                if fresh is not None and _owns_lease(fresh, worker_id):
                    repository.delete_auto_chunks(session, fresh.file_id)
                    queue.fail(
                        session, fresh, code=code, message=str(message)
                    )
                    session.commit()
                elif fresh is not None:
                    logger.warning(
                        "knowledge job %s lease lost (worker=%s, owner=%s); skipping failure overwrite",
                        job_id,
                        worker_id,
                        fresh.locked_by,
                    )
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

    session.commit()
    if _cancel_requested(session, job):
        raise JobCancelled()

    queue.set_stage(session, job, queue.STAGE_CHUNK, worker_id)
    settings = get_settings()
    page_headings: dict[int, str] | None = None
    if file_row.file_type == "pdf":
        from app.modules.document.pdf_router import extract_pdf_toc_headings
        from app.modules.file.storage import get_storage

        try:
            pdf_bytes = get_storage().read(file_row.storage_key)
            page_headings = extract_pdf_toc_headings(pdf_bytes) or None
        except Exception:  # noqa: BLE001 - 书签读取失败不影响正文分块
            page_headings = None
    target = settings.rag_chunk_target_chars
    chunks = split_markdown(
        pages,
        target=target,
        min_chars=settings.rag_chunk_min_chars,
        hard_cap=max(target, settings.rag_atomic_hard_cap_chars),
        overlap=settings.rag_chunk_fallback_overlap,
        table_page_target=settings.rag_table_page_chunk_chars,
        page_headings=page_headings,
    )
    if not chunks:
        raise UnprocessableError("文档没有可索引的分片")

    session.refresh(job)
    if not _owns_lease(job, worker_id):
        raise ConflictError("任务租约已失效")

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
    queue.update_progress(
        session,
        job,
        worker_id=worker_id,
        total_chunks=len(chunks),
        processed_chunks=0,
    )
    if _cancel_requested(session, job):
        raise JobCancelled()

    queue.set_stage(session, job, queue.STAGE_EMBED, worker_id)
    _embed(session, job, stored, client, worker_id)
    if _cancel_requested(session, job):
        raise JobCancelled()
    if not _owns_lease(job, worker_id):
        raise ConflictError("任务租约已失效")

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
        return _load_pages(session, file_row)

    existing = ocr_service.list_all_pages(session, file_row.id)
    if (
        existing
        and ocr_service.active_job(session, file_row.id) is None
        and not ocr_service.needs_reprepare(session, file_row.id, existing)
    ):
        _apply_page_stats(session, job, existing, worker_id=worker_id)
        queue.set_stage(session, job, queue.STAGE_NORMALIZE, worker_id)
        return [(page.page_no, page.text) for page in existing]

    queue.set_stage(session, job, queue.STAGE_PREPARE_PAGES, worker_id)

    def _progress(payload: dict) -> None:
        _write_page_progress(factory, job.id, payload, worker_id=worker_id)

    ocr_service.prepare_file(
        session,
        file_row,
        session_factory=factory,
        progress=_progress,
        should_cancel=lambda: _check_cancel(factory, job.id),
    )
    session.expire_all()
    if _cancel_requested(session, job):
        raise JobCancelled()
    prepared = ocr_service.list_all_pages(session, job.file_id)
    _apply_page_stats(session, job, prepared, worker_id=worker_id)
    queue.set_stage(session, job, queue.STAGE_NORMALIZE, worker_id)
    return [(page.page_no, page.text) for page in prepared]


def _apply_page_stats(
    session: Session,
    job: IndexJob,
    pages: list,
    *,
    worker_id: str | None = None,
) -> None:
    """把最终页数与 text/ocr/失败 分流统计写进任务，供完成后统一展示。"""
    native = sum(1 for page in pages if page.text_source == "native")
    ocr_count = sum(1 for page in pages if page.text_source == "ocr")
    latest_ocr = ocr_service.latest_job(session, job.file_id)
    if latest_ocr is not None and latest_ocr.total_pages >= len(pages):
        total = latest_ocr.total_pages
        processed = latest_ocr.processed_pages or latest_ocr.total_pages
        failed = max(0, processed - native - ocr_count)
    else:
        total = len(pages)
        processed = len(pages)
        failed = 0

    queue.update_progress(
        session,
        job,
        worker_id=worker_id,
        total_pages=total,
        processed_pages=processed,
        native_pages=native,
        ocr_pages=ocr_count,
        failed_pages=failed,
        current_page=None,
        current_route=None,
    )


def _write_page_progress(
    factory: sessionmaker[Session],
    job_id: uuid.UUID,
    payload: dict,
    *,
    worker_id: str | None = None,
) -> None:
    """把 OCR 页级进度镜像到知识库任务上（独立会话，避免与主事务互相影响）。"""
    try:
        with factory() as progress_session:
            job = repository.get_job(progress_session, job_id)
            if job is None:
                return
            fields: dict[str, object] = {}
            if "total" in payload:
                fields["total_pages"] = int(payload.get("total") or 0)
            if "processed" in payload:
                fields["processed_pages"] = int(payload.get("processed") or 0)
            if "current_page" in payload:
                fields["current_page"] = payload.get("current_page")
            if "route" in payload:
                fields["current_route"] = payload.get("route")
            if "native" in payload:
                fields["native_pages"] = int(payload.get("native") or 0)
            if "ocr" in payload:
                fields["ocr_pages"] = int(payload.get("ocr") or 0)
            if "failed" in payload:
                fields["failed_pages"] = int(payload.get("failed") or 0)
            queue.update_progress(
                progress_session, job, worker_id=worker_id, **fields
            )
    except ConflictError:
        logger.warning(
            "skipping page progress for job %s: lease lost (worker=%s)",
            job_id,
            worker_id,
        )
    except Exception:  # noqa: BLE001 - 进度写入失败不能中断页面准备
        logger.exception("failed to persist page progress for job %s", job_id)


def _embed(
    session: Session,
    job: IndexJob,
    stored: list,
    client,
    worker_id: str | None,
) -> None:
    active_model = job.embedding_model or getattr(
        getattr(client, "config", None), "model", None
    ) or EmbeddingConfig.from_settings().model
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
        for chunk_row, vector in zip(batch, vectors, strict=True):
            repository.add_embedding(
                session,
                chunk_id=chunk_row.id,
                model=active_model,
                vector=vector,
            )
        queue.update_progress(
            session,
            job,
            worker_id=worker_id,
            processed_chunks=start + len(batch),
        )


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


def _load_pages(session: Session, file_row) -> list[tuple[int, str]]:
    """取得非 PDF 文件的可索引文本：优先页文本，否则按类型解析原文。"""
    from app.modules.document import service as document_service
    from app.modules.file.storage import get_storage

    pages = ocr_service.list_all_pages(session, file_row.id)
    if pages:
        return [(page.page_no, page.text) for page in pages]
    data = get_storage().read(file_row.storage_key)
    text = document_service.extract_text(file_row.file_type, data)
    return [(1, text)]


def recover_interrupted(session: Session) -> int:
    """启动恢复：running 任务重新排队或标记 worker_lost。"""
    return queue.recover_running(
        session, max_attempts=get_settings().rag_job_max_attempts
    )


def invalidate_file(session: Session, file_id: uuid.UUID) -> None:
    """页文本更新：让旧任务失效；没有活动索引任务时才清理自动切片。"""
    active = repository.active_job(session, file_id)
    if active is None:
        repository.delete_auto_chunks(session, file_id)
    else:
        # 运行中的索引任务正在使用这些分片（可能处于 embed 阶段），
        # 此时删除会让它下一批插入 chunk_embeddings 撞外键。
        logger.warning(
            "skip deleting auto chunks for file %s: index job %s is active",
            file_id,
            active.id,
        )
    repository.mark_file_jobs_stale(
        session, file_id, "页文本已更新，请重新建立索引"
    )
    session.commit()


def shutdown() -> None:
    """Release pooled synchronous embedding HTTP connections on shutdown."""
    from app.modules.rag import embeddings as rag_embeddings

    rag_embeddings.close_shared_client()
