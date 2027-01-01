# 模块职责：OCR 任务服务：创建任务、后台逐页处理、进度、页文本和中断恢复。
# 对外函数：
# - start_job(session, file_id)：创建并提交页面准备任务。
# - latest_job(session, file_id)：读取最新任务状态。
# - page_source_counts(session, file_id)：统计 native/ocr 页数。
# - list_pages(session, file_id, *, offset=0, limit=50)：分页读取页文本。
# - get_pages_text(session, file_id)：有页文本时返回按页拼接文本，否则 None；供读取链路优先使用。
# - run_job(job_id, *, client=None, session_factory=None)：同步执行任务（API 线程/测试）。
# - recover_interrupted(session)：把上次进程残留的 running 任务标记 failed。
# - shutdown_worker()：关闭后台线程池。
"""OCR 任务服务：创建任务、后台逐页处理、页级文本读取。"""

from __future__ import annotations

import logging
import math
import time
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import pymupdf
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.infrastructure.database.session import get_session_factory
from app.modules.document.pdf_markdown import extract_page_markdown
from app.modules.document.pdf_router import (
    ROUTE_OCR,
    ROUTE_TEXT,
    inspect_pdf,
)
from app.modules.document.vlm_ocr import VlmOcrClient, VlmOcrConfig
from app.modules.file import service as file_service
from app.modules.file.storage import get_storage
from app.modules.ocr import repository
from app.modules.ocr.models import FilePage, OcrJob
from app.shared.exceptions import (
    ConflictError,
    NotFoundError,
    ProviderError,
    UnprocessableError,
)

logger = logging.getLogger("mousehole.ocr")

_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ocr-job")
_OCR_WAIT_POLL_SECONDS = 0.5
_OCR_WAIT_TIMEOUT_SECONDS = 1800.0


def _dpi() -> int:
    """渲染 DPI：统一从 Settings 读取，避免与 .env/Docker 配置漂移。"""
    return get_settings().ocr_dpi


def _threshold() -> float:
    """扫描页判定阈值（图片覆盖率百分比，0–100）。"""
    return get_settings().ocr_image_coverage_threshold


def _max_pixels() -> int:
    """单页图像像素上限；超过时按比例降采样，避免 VLM 上下文被图片挤满。"""
    return get_settings().ocr_vlm_max_pixels


def _ocr_enabled() -> bool:
    """是否启用扫描/图片页 VLM OCR；优先读取运行时热配置，关闭时跳过图片页并显式留痕。"""
    from app.modules.model import runtime_services

    return bool(runtime_services.get_ocr_config()["enabled"])


def _format_page_list(pages: list[int], limit: int = 10) -> str:
    shown = "、".join(str(p) for p in pages[:limit])
    suffix = " 等" if len(pages) > limit else ""
    return f"第 {shown} 页{suffix}"


def _render_scale(
    width: float, height: float, dpi: int, max_pixels: int
) -> float:
    """计算渲染缩放：优先使用配置 DPI，超出像素上限时等比缩小。"""
    scale = dpi / 72.0
    if width <= 0 or height <= 0:
        return scale
    pixels = (width * scale) * (height * scale)
    if pixels > max_pixels:
        scale = math.sqrt(max_pixels / (width * height))
    return scale


def start_job(session: Session, file_id: uuid.UUID) -> OcrJob:
    """创建并提交一次页面准备任务（文本页 native + 扫描页 OCR）。"""
    file = file_service.get_file(session, file_id)
    if file.file_type != "pdf":
        raise UnprocessableError(
            "只有 PDF 支持页面准备/OCR",
            details={"file_id": str(file_id), "file_type": file.file_type},
        )
    active = repository.active_job(session, file.id)
    if active is not None:
        raise ConflictError(
            "该文件已有运行中的页面准备任务",
            details={"job_id": str(active.id), "status": active.status},
        )
    # 索引任务会自动准备页面；索引进行中不再允许单独再起 OCR，避免双写。
    from app.modules.rag import service as rag_service

    if rag_service.active_job(session, file.id) is not None:
        raise ConflictError(
            "该文件正在建立索引，页面准备会自动完成",
            details={"file_id": str(file.id)},
        )

    data = get_storage().read(file.storage_key)
    inspection = inspect_pdf(data, threshold=_threshold())
    job = repository.create_job(
        session,
        file_id=file.id,
        route=inspection.route,
        total_pages=inspection.page_count,
        image_coverage=inspection.image_coverage,
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise ConflictError(
            "该文件已有运行中的页面准备任务",
            details={"file_id": str(file.id)},
        ) from exc
    session.refresh(job)
    _executor.submit(_submit_job, job.id)
    return job


def _submit_job(job_id: uuid.UUID) -> None:
    try:
        run_job(job_id)
    except Exception:  # noqa: BLE001 - 后台线程必须留日志，不能静默
        logger.exception("ocr job %s crashed", job_id)


def latest_job(session: Session, file_id: uuid.UUID) -> OcrJob | None:
    file_service.get_file(session, file_id)
    return repository.latest_job(session, file_id)


def page_source_counts(
    session: Session, file_id: uuid.UUID
) -> tuple[int, int]:
    return repository.page_source_counts(session, file_id)


def list_pages(
    session: Session,
    file_id: uuid.UUID,
    *,
    offset: int = 0,
    limit: int = 50,
) -> tuple[int, list[FilePage]]:
    file_service.get_file(session, file_id)
    return (
        repository.count_pages(session, file_id),
        repository.list_pages(
            session, file_id, offset=offset, limit=limit
        ),
    )


def list_all_pages(session: Session, file_id: uuid.UUID) -> list[FilePage]:
    """返回文件的全部页文本行（供 RAG 索引等模块使用，不暴露 repository）。"""
    return repository.all_pages(session, file_id)


def active_job(session: Session, file_id: uuid.UUID) -> OcrJob | None:
    """该文件当前排队/运行中的页面准备任务。"""
    return repository.active_job(session, file_id)


def get_pages_text(session: Session, file_id: uuid.UUID) -> str | None:
    """有页级文本时返回按页拼接的文本；没有则 None。"""
    pages = repository.all_pages(session, file_id)
    if not pages:
        return None
    chunks: list[str] = []
    for page in pages:
        header = f"--- 第 {page.page_no} 页 ---"
        chunks.append(f"{header}\n{page.text}".rstrip())
    return "\n\n".join(chunks)


def _normalize(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n").strip()


def _invalidate_rag_index(session: Session, file_id: uuid.UUID) -> None:
    """页文本更新后让已有 RAG 索引失效；失败不阻断 OCR 结果。"""
    try:
        from app.modules.rag import service as rag_service

        rag_service.invalidate_file(session, file_id)
    except Exception:  # noqa: BLE001 - 派生索引失效不能回滚 OCR 结果
        logger.exception("failed to invalidate RAG index for file %s", file_id)


def _wait_for_ocr_job(
    job_id: uuid.UUID,
    *,
    session_factory: sessionmaker[Session] | None,
    progress: Callable[[dict], None] | None,
    should_cancel: Callable[[], bool] | None = None,
) -> str | None:
    """等待已有 OCR 任务结束；等待期间刷新心跳并响应协作式取消。"""
    factory = session_factory or get_session_factory()
    deadline = time.monotonic() + _OCR_WAIT_TIMEOUT_SECONDS
    while True:
        if should_cancel is not None and should_cancel():
            return "cancelled"
        with factory() as probe:
            job = repository.get_job(probe, job_id)
            if job is None:
                return None
            status = job.status
            payload = {
                "total": job.total_pages,
                "processed": job.processed_pages,
                "current_page": job.processed_pages or None,
            }
        if status not in ("pending", "running"):
            return status
        if progress is not None:
            try:
                progress(payload)
            except Exception:  # noqa: BLE001 - 进度回调失败不能中断等待
                logger.exception("ocr wait progress failed for job %s", job_id)
        if time.monotonic() >= deadline:
            raise UnprocessableError("页面准备超时，请稍后重试")
        time.sleep(_OCR_WAIT_POLL_SECONDS)


def needs_reprepare(
    session: Session,
    file_id: uuid.UUID,
    existing_pages: list[FilePage] | None = None,
) -> bool:
    """判定 PDF 是否需要重新执行页面准备（缺页、上次失败，或未生成页文本）。"""
    pages = (
        existing_pages
        if existing_pages is not None
        else repository.all_pages(session, file_id)
    )
    if not pages:
        return True
    if not _ocr_enabled():
        return False
    latest = repository.latest_job(session, file_id)
    if latest is not None and (
        latest.status == "failed"
        or (latest.total_pages > 0 and len(pages) < latest.total_pages)
    ):
        return True
    return False


def clear_pages(session: Session, file_id: uuid.UUID) -> int:
    """清空 PDF 已有页文本以触发强制重解析；不自行 commit，由调用方原子提交。"""
    if repository.active_job(session, file_id) is not None:
        raise ConflictError("该文件正在执行页面准备，请等待完成后再重新解析")
    return repository.delete_pages(session, file_id)


def prepare_file(
    session: Session,
    file_row,
    *,
    session_factory: sessionmaker[Session] | None = None,
    progress: Callable[[dict], None] | None = None,
    should_cancel: Callable[[], bool] | None = None,
    force: bool = False,
) -> OcrJob | None:
    """按需为 PDF 准备页文本；已有页文本或非 PDF 时返回 None。

    供知识库流水线调用：先路由（text/ocr）、再逐页处理，期间把页级进度
    通过 progress 回调镜像到索引任务上。
    """
    if file_row.file_type != "pdf":
        return None

    # 同一文件已有页面准备任务时，等它结束并复用结果，避免两个 OCR 任务
    # 同时 delete_pages / 写同一页导致唯一键冲突、互相清理。
    # 即使已有部分页文本也必须等：活动任务会先 delete_pages 再逐页重写，
    # 此时把旧/部分页当成最终结果会让索引建在残缺页面上。
    while (active := repository.active_job(session, file_row.id)) is not None:
        status = _wait_for_ocr_job(
            active.id,
            session_factory=session_factory,
            progress=progress,
            should_cancel=should_cancel,
        )
        if should_cancel is not None and should_cancel():
            return None
        session.expire_all()
        if status == "failed":
            waited = repository.get_job(session, active.id)
            raise UnprocessableError(
                (waited.error if waited and waited.error else None)
                or "PDF 页面准备失败"
            )
        if status == "cancelled":
            raise UnprocessableError("页面准备任务已取消")

    if not force and not needs_reprepare(session, file_row.id):
        return None

    data = get_storage().read(file_row.storage_key)
    inspection = inspect_pdf(data, threshold=_threshold())
    job = repository.create_job(
        session,
        file_id=file_row.id,
        route=inspection.route,
        total_pages=inspection.page_count,
        image_coverage=inspection.image_coverage,
    )
    session.commit()
    session.refresh(job)
    # 索引流水线自己编排页面准备，完成后无需反向把自身标成 stale。
    run_job(
        job.id,
        session_factory=session_factory,
        progress=progress,
        invalidate_index=False,
        should_cancel=should_cancel,
    )
    session.expire_all()
    fresh = repository.get_job(session, job.id)
    if fresh is not None:
        if fresh.status == "cancelled":
            return fresh
        if fresh.status == "failed":
            raise UnprocessableError(fresh.error or "PDF 页面准备失败")
        return fresh
    return job


def run_job(
    job_id: uuid.UUID,
    *,
    client: VlmOcrClient | None = None,
    session_factory: sessionmaker[Session] | None = None,
    progress: Callable[[dict], None] | None = None,
    invalidate_index: bool = True,
    should_cancel: Callable[[], bool] | None = None,
) -> None:
    """同步执行任务；API 线程、知识库 worker 与测试都可调用。

    progress 回调参数：total/processed/current_page/route/native/ocr/failed。
    回调异常只记日志，不能中断页面准备。
    """
    factory = session_factory or get_session_factory()
    with factory() as session:
        job = repository.get_job(session, job_id)
        if job is None:
            raise NotFoundError(
                "OCR 任务不存在", details={"job_id": str(job_id)}
            )
        if job.status not in ("pending", "running"):
            return

        owns_client = False
        doc: pymupdf.Document | None = None
        try:
            file = file_service.get_file(session, job.file_id)
            data = get_storage().read(file.storage_key)
            inspection = inspect_pdf(data, threshold=_threshold())
            routes = {
                page.page_no: page.route for page in inspection.pages
            }
            ocr_page_count = sum(
                1 for route in routes.values() if route == ROUTE_OCR
            )
            ocr_enabled = _ocr_enabled()
            native_page_count = 0
            ocr_processed_count = 0
            failed_pages = 0
            skipped_ocr_pages: list[int] = []
            warnings: list[str] = []

            def emit(page_no: int, route: str) -> None:
                if progress is None:
                    return
                try:
                    progress(
                        {
                            "total": job.total_pages,
                            "processed": page_no,
                            "current_page": page_no,
                            "route": route,
                            "native": native_page_count,
                            "ocr": ocr_processed_count,
                            "failed": failed_pages,
                        }
                    )
                except Exception:  # noqa: BLE001 - 进度回调不能中断 OCR
                    logger.exception(
                        "ocr progress callback failed for job %s", job_id
                    )

            repository.delete_pages(session, file.id)
            repository.mark_started(session, job)
            session.commit()

            if (
                ocr_enabled
                and any(route == ROUTE_OCR for route in routes.values())
                and client is None
            ):
                client = VlmOcrClient(VlmOcrConfig.from_settings())
                owns_client = True

            doc = pymupdf.open(stream=data, filetype="pdf")
            for page_no, page in enumerate(doc, start=1):
                if should_cancel is not None and should_cancel():
                    repository.delete_pages(session, file.id)
                    job.status = "cancelled"
                    job.completed_at = datetime.now(timezone.utc)
                    job.error = None
                    session.commit()
                    logger.info("ocr job %s cancelled during page loop", job_id)
                    return

                page_route = routes.get(page_no, ROUTE_TEXT)
                if page_route == ROUTE_TEXT:
                    text = _normalize(extract_page_markdown(page))
                    source = "native"
                    native_page_count += 1
                elif not ocr_enabled:
                    skipped_ocr_pages.append(page_no)
                    repository.mark_progress(session, job, page_no)
                    session.commit()
                    emit(page_no, ROUTE_OCR)
                    continue
                else:
                    assert client is not None
                    scale = _render_scale(
                        page.rect.width,
                        page.rect.height,
                        _dpi(),
                        _max_pixels(),
                    )
                    pixmap = page.get_pixmap(
                        matrix=pymupdf.Matrix(scale, scale),
                        colorspace=pymupdf.csRGB,
                        alpha=False,
                    )
                    try:
                        text = _normalize(
                            client.recognize_page(
                                pixmap.tobytes("png"), page_no
                            )
                        )
                    except ProviderError as exc:
                        # 单页 OCR 失败不应丢掉整本书的文本页；记录页级警告，
                        # 继续处理后续页面，最后由 job.error 显式暴露。
                        failed_pages += 1
                        warnings.append(f"第 {page_no} 页：{exc.message}")
                        repository.mark_progress(
                            session, job, page_no
                        )
                        session.commit()
                        emit(page_no, ROUTE_OCR)
                        continue
                    finally:
                        pixmap = None
                    source = "ocr"
                    ocr_processed_count += 1

                repository.add_page(
                    session,
                    file_id=file.id,
                    page_no=page_no,
                    text=text,
                    text_source=source,
                )
                repository.mark_progress(session, job, page_no)
                session.commit()
                emit(page_no, page_route)

            if (
                skipped_ocr_pages
                and native_page_count == 0
                and ocr_processed_count == 0
            ):
                repository.mark_failed(
                    session,
                    job,
                    f"OCR 已关闭（OCR_ENABLED=false），该 PDF 全部 {len(skipped_ocr_pages)} 页均为扫描/图片页，无法提取原生文本",
                )
                session.commit()
                if invalidate_index:
                    _invalidate_rag_index(session, job.file_id)
                logger.warning(
                    "ocr job %s: OCR disabled and all %s pages require OCR",
                    job_id,
                    len(skipped_ocr_pages),
                )
                return

            if (
                failed_pages
                and failed_pages >= ocr_page_count
                and native_page_count == 0
            ):
                repository.mark_failed(
                    session,
                    job,
                    "OCR 页全部失败：" + "；".join(warnings),
                )
                session.commit()
                if invalidate_index:
                    _invalidate_rag_index(session, job.file_id)
                logger.warning(
                    "ocr job %s: all %s OCR pages failed",
                    job_id,
                    failed_pages,
                )
                return

            warning_parts: list[str] = []
            if failed_pages:
                warning_parts.append(
                    f"{failed_pages} 页 OCR 失败，已保留其余页文本：" + "；".join(warnings)
                )
            if skipped_ocr_pages:
                warning_parts.append(
                    f"已跳过 {len(skipped_ocr_pages)} 页扫描/图片页（OCR_ENABLED=false）："
                    + _format_page_list(skipped_ocr_pages)
                )
            warning = "；".join(warning_parts) if warning_parts else None
            repository.mark_completed(session, job, warning=warning)
            session.commit()
            if invalidate_index:
                _invalidate_rag_index(session, file.id)
        except Exception as exc:  # noqa: BLE001 - 失败必须落库并清理半成品
            session.rollback()
            message = getattr(exc, "message", None) or (
                f"{exc.__class__.__name__}: {exc}"
            )
            try:
                job = repository.get_job(session, job_id)
                if job is not None:
                    repository.delete_pages(session, job.file_id)
                    repository.mark_failed(session, job, str(message))
                    session.commit()
                    if invalidate_index:
                        _invalidate_rag_index(session, job.file_id)
            except Exception:  # noqa: BLE001
                session.rollback()
                logger.exception(
                    "failed to mark ocr job %s as failed", job_id
                )
            logger.warning("ocr job %s failed: %s", job_id, message)
        finally:
            if doc is not None:
                doc.close()
            if owns_client and client is not None:
                client.close()


def recover_interrupted(session: Session) -> int:
    return repository.recover_interrupted_jobs(session)


def shutdown_worker() -> None:
    _executor.shutdown(wait=False, cancel_futures=True)
