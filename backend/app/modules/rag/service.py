# 模块职责：RAG 索引任务：分片、调用 embedding、写入 file_chunks/chunk_embeddings。
# 对外函数：
# - start_job(session, file_id)：创建并提交索引任务。
# - latest_job(session, file_id)：读取最新索引任务。
# - run_job(job_id, *, client=None, session_factory=None)：同步执行任务。
# - recover_interrupted(session) / shutdown_worker()：启动恢复与关闭。
from __future__ import annotations

import hashlib
import logging
import uuid
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.infrastructure.database.session import get_session_factory
from app.modules.file import service as file_service
from app.modules.ocr import repository as ocr_repository
from app.modules.rag import repository
from app.modules.rag.chunker import split_pages
from app.modules.rag.embeddings import EmbeddingClient
from app.modules.rag.models import IndexJob
from app.shared.exceptions import ConflictError, NotFoundError, UnprocessableError

logger = logging.getLogger("mousehole.rag")

_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="rag-index")
_BATCH_SIZE = 16


def start_job(session: Session, file_id: uuid.UUID) -> IndexJob:
    file_row = file_service.get_file(session, file_id)
    pages = ocr_repository.all_pages(session, file_id)
    if not pages:
        raise UnprocessableError(
            "该文件还没有页文本，请先完成 OCR / 解析页面",
            details={"file_id": str(file_id)},
        )
    active = repository.active_job(session, file_id)
    if active is not None:
        raise ConflictError(
            "该文件已有运行中的索引任务",
            details={"job_id": str(active.id), "status": active.status},
        )
    settings = get_settings()
    job = repository.create_job(
        session,
        file_id=file_row.id,
        embedding_model=settings.rag_embedding_model,
    )
    session.commit()
    session.refresh(job)
    _executor.submit(_submit_job, job.id)
    return job


def _submit_job(job_id: uuid.UUID) -> None:
    try:
        run_job(job_id)
    except Exception:  # noqa: BLE001 - 后台线程必须留日志
        logger.exception("rag index job %s crashed", job_id)


def latest_job(session: Session, file_id: uuid.UUID) -> IndexJob | None:
    file_service.get_file(session, file_id)
    return repository.latest_job(session, file_id)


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


def _content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def run_job(
    job_id: uuid.UUID,
    *,
    client=None,
    session_factory: sessionmaker[Session] | None = None,
) -> None:
    factory = session_factory or get_session_factory()
    with factory() as session:
        job = repository.get_job(session, job_id)
        if job is None:
            raise NotFoundError(
                "索引任务不存在", details={"job_id": str(job_id)}
            )
        if job.status not in ("pending", "running"):
            return

        owns_client = False
        try:
            file_row = file_service.get_file(session, job.file_id)
            pages = ocr_repository.all_pages(session, job.file_id)
            chunks = split_pages(
                ((page.page_no, page.text) for page in pages),
                chunk_size=get_settings().rag_chunk_size,
                chunk_overlap=get_settings().rag_chunk_overlap,
                table_chunk_size=get_settings().rag_table_chunk_size,
            )
            if not chunks:
                raise UnprocessableError(
                    "页文本为空，无法建立索引",
                    details={"file_id": str(job.file_id)},
                )

            repository.delete_chunks(session, job.file_id)
            repository.mark_started(session, job, len(chunks))
            session.commit()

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
                        content_hash=_content_hash(chunk.text),
                    )
                )
            session.commit()

            if client is None:
                client = EmbeddingClient()
                owns_client = True

            for start in range(0, len(stored), _BATCH_SIZE):
                batch = stored[start : start + _BATCH_SIZE]
                vectors = client.embed_texts([item.text for item in batch])
                if len(vectors) != len(batch):
                    raise UnprocessableError(
                        "Embedding 返回数量与分片数量不一致",
                        details={
                            "expected": len(batch),
                            "actual": len(vectors),
                        },
                    )
                for chunk_row, vector in zip(batch, vectors):
                    repository.add_embedding(
                        session,
                        chunk_id=chunk_row.id,
                        model=job.embedding_model,
                        vector=vector,
                    )
                repository.mark_progress(
                    session, job, start + len(batch)
                )
                session.commit()

            repository.mark_completed(session, job)
            session.commit()
        except Exception as exc:  # noqa: BLE001 - 失败必须落库并清理半成品
            session.rollback()
            message = getattr(exc, "message", None) or (
                f"{exc.__class__.__name__}: {exc}"
            )
            try:
                job = repository.get_job(session, job_id)
                if job is not None:
                    repository.delete_chunks(session, job.file_id)
                    repository.mark_failed(session, job, str(message))
                    session.commit()
            except Exception:  # noqa: BLE001
                session.rollback()
                logger.exception("failed to mark rag job %s failed", job_id)
            logger.warning("rag job %s failed: %s", job_id, message)
        finally:
            if owns_client and client is not None:
                client.close()


def recover_interrupted(session: Session) -> int:
    return repository.recover_interrupted_jobs(session)


def invalidate_file(session: Session, file_id: uuid.UUID) -> None:
    """页文本被重新生成时，删除旧分片并让旧索引任务失效。"""
    repository.delete_chunks(session, file_id)
    repository.mark_file_jobs_stale(
        session, file_id, "页文本已更新，请重新建立索引"
    )
    session.commit()


def shutdown_worker() -> None:
    _executor.shutdown(wait=False, cancel_futures=True)
