"""OCR API/job integration tests（不调用真实 VLM）。"""

from __future__ import annotations

import time
import uuid

import pymupdf
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.modules.ocr import repository as ocr_repository
from app.modules.ocr import service as ocr_service
from app.modules.rag import repository as rag_repository
from app.shared.exceptions import ProviderError


def _png_bytes() -> bytes:
    pixmap = pymupdf.Pixmap(
        pymupdf.csRGB, pymupdf.IRect(0, 0, 8, 8), False
    )
    pixmap.clear_with(255)
    return pixmap.tobytes("png")


def _text_pdf(text: str = "hello native") -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=320, height=240)
    page.insert_text((40, 80), text, fontsize=16)
    data = doc.tobytes()
    doc.close()
    return data


def _image_pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=320, height=240)
    page.insert_image(page.rect, stream=_png_bytes())
    data = doc.tobytes()
    doc.close()
    return data


class _FakeVlm:
    def recognize_page(self, image_png: bytes, page_no: int) -> str:
        assert image_png.startswith(b"\x89PNG")
        return f"扫描页 {page_no} 的文字"


def _upload_pdf(client: TestClient, name: str, data: bytes) -> str:
    response = client.post(
        "/api/v1/files",
        files={"file": (name, data, "application/pdf")},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _wait_job(
    client: TestClient, file_id: str, timeout: float = 5.0
) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        response = client.get(f"/api/v1/files/{file_id}/ocr")
        assert response.status_code == 200, response.text
        job = response.json()
        if job is not None and job["status"] in (
            "completed",
            "failed",
        ):
            return job
        time.sleep(0.02)
    raise AssertionError("OCR job did not settle in time")


class _ImmediateExecutor:
    """让 API 测试中的任务在当前线程完成，避免 SQLite 线程竞态。"""

    def submit(self, fn, *args):
        fn(*args)


def test_text_pdf_job_completes_and_serves_pages(
    client: TestClient,
    session_factory: sessionmaker[Session],
    monkeypatch,
) -> None:
    # API 创建的任务在后台线程执行；测试中改为同步执行，避免 SQLite
    # 多线程连接导致的偶发超时。
    monkeypatch.setattr(
        ocr_service, "get_session_factory", lambda: session_factory
    )
    monkeypatch.setattr(ocr_service, "_executor", _ImmediateExecutor())
    file_id = _upload_pdf(client, "native.pdf", _text_pdf())

    started = client.post(f"/api/v1/files/{file_id}/ocr")
    assert started.status_code == 202, started.text
    job = _wait_job(client, file_id)
    assert job["status"] == "completed", job
    assert job["route"] == "text"
    assert job["processed_pages"] == 1
    assert job["native_pages"] == 1
    assert job["ocr_pages"] == 0
    assert job["current_page"] is None

    pages = client.get(f"/api/v1/files/{file_id}/pages")
    assert pages.status_code == 200
    body = pages.json()
    assert body["total"] == 1
    assert body["pages"][0]["text_source"] == "native"
    assert "hello native" in body["pages"][0]["text"]

    content = client.get(f"/api/v1/files/{file_id}/content")
    assert content.status_code == 200
    assert "hello native" in content.json()["text"]
    assert "第 1 页" in content.json()["text"]


def test_ocr_job_persists_vlm_pages(
    client: TestClient,
    db_session: Session,
    session_factory: sessionmaker[Session],
) -> None:
    file_id = _upload_pdf(client, "scan.pdf", _image_pdf())
    job = ocr_repository.create_job(
        db_session,
        file_id=uuid.UUID(file_id),
        route="ocr",
        total_pages=1,
        image_coverage=99.9,
    )
    db_session.commit()

    ocr_service.run_job(
        job.id,
        client=_FakeVlm(),  # type: ignore[arg-type]
        session_factory=session_factory,
    )

    refreshed = client.get(f"/api/v1/files/{file_id}/ocr")
    assert refreshed.status_code == 200
    assert refreshed.json()["status"] == "completed"
    pages = client.get(f"/api/v1/files/{file_id}/pages").json()
    assert pages["pages"][0]["text_source"] == "ocr"
    assert "扫描页 1" in pages["pages"][0]["text"]


def _image_pdf_pages(count: int = 2) -> bytes:
    doc = pymupdf.open()
    for _ in range(count):
        page = doc.new_page(width=320, height=240)
        page.insert_image(page.rect, stream=_png_bytes())
    data = doc.tobytes()
    doc.close()
    return data


class _FailingFirstPageVlm:
    def recognize_page(self, image_png: bytes, page_no: int) -> str:
        if page_no == 1:
            raise ProviderError("第 1 页模拟识别失败")
        return f"扫描页 {page_no} 的文字"


class _AlwaysFailVlm:
    def recognize_page(self, image_png: bytes, page_no: int) -> str:
        raise ProviderError(f"第 {page_no} 页模拟识别失败")


def test_ocr_job_fails_when_all_ocr_pages_fail(
    client: TestClient,
    db_session: Session,
    session_factory: sessionmaker[Session],
) -> None:
    file_id = _upload_pdf(client, "all-fail.pdf", _image_pdf_pages(2))
    job = ocr_repository.create_job(
        db_session,
        file_id=uuid.UUID(file_id),
        route="ocr",
        total_pages=2,
        image_coverage=99.9,
    )
    db_session.commit()

    ocr_service.run_job(
        job.id,
        client=_AlwaysFailVlm(),  # type: ignore[arg-type]
        session_factory=session_factory,
    )

    latest = client.get(f"/api/v1/files/{file_id}/ocr").json()
    assert latest["status"] == "failed"
    assert "全部失败" in latest["error"]


def test_ocr_job_keeps_successful_pages_when_one_page_fails(
    client: TestClient,
    db_session: Session,
    session_factory: sessionmaker[Session],
) -> None:
    file_id = _upload_pdf(client, "partial.pdf", _image_pdf_pages(2))
    job = ocr_repository.create_job(
        db_session,
        file_id=uuid.UUID(file_id),
        route="ocr",
        total_pages=2,
        image_coverage=99.9,
    )
    db_session.commit()

    ocr_service.run_job(
        job.id,
        client=_FailingFirstPageVlm(),  # type: ignore[arg-type]
        session_factory=session_factory,
    )

    latest = client.get(f"/api/v1/files/{file_id}/ocr").json()
    assert latest["status"] == "completed"
    assert latest["processed_pages"] == 2
    assert latest["failed_pages"] == 1
    assert "第 1 页" in latest["error"]

    pages = client.get(f"/api/v1/files/{file_id}/pages").json()
    assert pages["total"] == 1
    assert pages["pages"][0]["page_no"] == 2
    assert pages["pages"][0]["text_source"] == "ocr"


def test_ocr_start_conflicts_with_active_index(
    client: TestClient,
    session_factory: sessionmaker[Session],
) -> None:
    file_id = _upload_pdf(client, "native.pdf", _text_pdf())
    with session_factory() as session:
        job = rag_repository.create_job(
            session,
            file_id=uuid.UUID(file_id),
            embedding_model="fake-embed",
        )
        job.status = "running"
        job.locked_by = "test-worker"
        session.commit()

    response = client.post(f"/api/v1/files/{file_id}/ocr")
    assert response.status_code == 409, response.text
    assert response.json()["error"]["code"] == "conflict"


def test_ocr_rejects_non_pdf(client: TestClient) -> None:
    uploaded = client.post(
        "/api/v1/files",
        files={"file": ("notes.md", b"# hello", "text/markdown")},
    ).json()
    response = client.post(f"/api/v1/files/{uploaded['id']}/ocr")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "unprocessable"


def test_pages_unknown_file_returns_404(client: TestClient) -> None:
    response = client.get(f"/api/v1/files/{uuid.uuid4()}/pages")
    assert response.status_code == 404


def _mixed_pdf() -> bytes:
    doc = pymupdf.open()
    text_page = doc.new_page(width=320, height=240)
    text_page.insert_text((40, 80), "native only page", fontsize=16)
    image_page = doc.new_page(width=320, height=240)
    image_page.insert_image(image_page.rect, stream=_png_bytes())
    data = doc.tobytes()
    doc.close()
    return data


def test_ocr_disabled_skips_scanned_pages_on_mixed_pdf(
    client: TestClient,
    session_factory: sessionmaker[Session],
    monkeypatch,
) -> None:
    from app.core.config import clear_settings_cache

    monkeypatch.setenv("OCR_ENABLED", "false")
    clear_settings_cache()

    def _must_not_create_client(*args, **kwargs):
        raise AssertionError("VlmOcrClient must not be created when OCR_ENABLED=false")

    monkeypatch.setattr(ocr_service, "VlmOcrClient", _must_not_create_client)

    file_id = _upload_pdf(client, "mixed_skip.pdf", _mixed_pdf())
    with session_factory() as session:
        job = ocr_repository.create_job(
            session,
            file_id=uuid.UUID(file_id),
            route="mixed",
            total_pages=2,
            image_coverage=50.0,
        )
        session.commit()
        job_id = job.id

    ocr_service.run_job(job_id, session_factory=session_factory)

    latest = client.get(f"/api/v1/files/{file_id}/ocr").json()
    assert latest["status"] == "completed"
    assert latest["processed_pages"] == 2
    assert latest["native_pages"] == 1
    assert latest["ocr_pages"] == 0
    assert "OCR_ENABLED=false" in latest["error"]
    assert "第 2 页" in latest["error"]

    pages = client.get(f"/api/v1/files/{file_id}/pages").json()
    assert pages["total"] == 1
    assert pages["pages"][0]["page_no"] == 1
    assert pages["pages"][0]["text_source"] == "native"


def test_ocr_disabled_fails_explicitly_on_pure_scanned_pdf(
    client: TestClient,
    session_factory: sessionmaker[Session],
    monkeypatch,
) -> None:
    from app.core.config import clear_settings_cache

    monkeypatch.setenv("OCR_ENABLED", "false")
    clear_settings_cache()

    file_id = _upload_pdf(client, "scan_only.pdf", _image_pdf())
    with session_factory() as session:
        job = ocr_repository.create_job(
            session,
            file_id=uuid.UUID(file_id),
            route="ocr",
            total_pages=1,
            image_coverage=100.0,
        )
        session.commit()
        job_id = job.id

    ocr_service.run_job(job_id, session_factory=session_factory)

    latest = client.get(f"/api/v1/files/{file_id}/ocr").json()
    assert latest["status"] == "failed"
    assert "OCR_ENABLED=false" in latest["error"]


def test_needs_reprepare_detects_missing_pages_and_respects_ocr_enabled(
    client: TestClient,
    session_factory: sessionmaker[Session],
    monkeypatch,
) -> None:
    from app.core.config import clear_settings_cache

    monkeypatch.setenv("OCR_ENABLED", "true")
    clear_settings_cache()

    file_id = uuid.UUID(_upload_pdf(client, "partial.pdf", _mixed_pdf()))
    with session_factory() as session:
        job = ocr_repository.create_job(
            session,
            file_id=file_id,
            route="mixed",
            total_pages=2,
            image_coverage=50.0,
        )
        ocr_repository.add_page(
            session,
            file_id=file_id,
            page_no=1,
            text="page 1",
            text_source="native",
        )
        ocr_repository.mark_completed(session, job, warning="1 页 OCR 失败")
        session.commit()

        assert ocr_service.needs_reprepare(session, file_id) is True

        monkeypatch.setenv("OCR_ENABLED", "false")
        clear_settings_cache()
        assert ocr_service.needs_reprepare(session, file_id) is False

        monkeypatch.setenv("OCR_ENABLED", "true")
        clear_settings_cache()
        ocr_repository.add_page(
            session,
            file_id=file_id,
            page_no=2,
            text="page 2",
            text_source="ocr",
        )
        session.commit()
        assert ocr_service.needs_reprepare(session, file_id) is False


def test_start_index_reparse_clears_pdf_pages_and_blocks_when_active(
    client: TestClient,
    session_factory: sessionmaker[Session],
) -> None:
    file_id = _upload_pdf(client, "reparse.pdf", _text_pdf())
    with session_factory() as session:
        ocr_repository.add_page(
            session,
            file_id=uuid.UUID(file_id),
            page_no=1,
            text="stale page text",
            text_source="native",
        )
        session.commit()

    first = client.post(f"/api/v1/files/{file_id}/index?reparse=true")
    assert first.status_code == 202, first.text
    assert client.get(f"/api/v1/files/{file_id}/pages").json()["total"] == 0

    # 模拟重新写入页文本后再次触发 reparse：活动索引任务必须先拦截 409，不得清空页文本。
    with session_factory() as session:
        ocr_repository.add_page(
            session,
            file_id=uuid.UUID(file_id),
            page_no=1,
            text="fresh page text",
            text_source="native",
        )
        session.commit()

    second = client.post(f"/api/v1/files/{file_id}/index?reparse=true")
    assert second.status_code == 409, second.text
    assert client.get(f"/api/v1/files/{file_id}/pages").json()["total"] == 1
