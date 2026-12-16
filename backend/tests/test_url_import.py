from __future__ import annotations

import socket

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.file import url_importer
from app.modules.file.service import import_url_file
from app.modules.task import schemas as task_schemas
from app.modules.task import service as task_service
from app.shared.exceptions import PayloadTooLargeError, UnprocessableError


@pytest.mark.parametrize(
    "bad_url",
    [
        "http://127.0.0.1:8000/secret",
        "http://localhost:8090/",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.5/admin",
        "http://192.168.1.1/",
        "file:///etc/passwd",
        "ftp://example.com/a.txt",
    ],
)
def test_validate_public_url_blocks_private_and_non_http(bad_url: str) -> None:
    with pytest.raises(UnprocessableError):
        url_importer.validate_public_url(bad_url)


def test_import_url_extracts_clean_markdown_and_attaches_to_task(
    client: TestClient, db_session: Session, monkeypatch
) -> None:
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, port, type=0: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))
        ],
    )

    sample_html = """<!doctype html>
    <html>
      <head>
        <title>示例技术文章 - 站点名</title>
        <meta property="og:title" content="Local-first 工作台设计笔记" />
      </head>
      <body>
        <nav><a href="/home">首页</a><a href="/login">登录</a></nav>
        <article>
          <h1>Local-first 工作台设计笔记</h1>
          <p>本文讨论 <strong>上下文隔离</strong> 与 <em>版本化成果</em> 的设计原则。</p>
          <h2>核心要点</h2>
          <ul>
            <li>文件仅存储一份，引用按任务显式控制。</li>
            <li>所有 <code>Artifact</code> 版本只追加，不覆盖历史。</li>
          </ul>
          <blockquote>引用片段也应当清晰保留结构。</blockquote>
        </article>
        <footer>Copyright 2026</footer>
      </body>
    </html>"""

    transport = httpx.MockTransport(
        lambda request: httpx.Response(
            200,
            headers={"content-type": "text/html; charset=utf-8"},
            text=sample_html,
        )
    )

    task = task_service.create_task(
        db_session, task_schemas.TaskCreate(title="网页导入任务")
    )
    imported = import_url_file(
        db_session,
        url="https://example.com/articles/local-first",
        task_id=task.id,
        transport=transport,
    )

    assert imported.file_type == "md"
    assert imported.filename == "Local-first 工作台设计笔记.md"

    content = client.get(f"/api/v1/files/{imported.id}/content").json()["text"]
    assert "来源：https://example.com/articles/local-first" in content
    assert "**上下文隔离**" in content
    assert "版本化成果" in content
    assert "Copyright 2026" not in content
    assert "登录" not in content

    task_files = client.get(f"/api/v1/tasks/{task.id}/files").json()
    assert any(item["file"]["id"] == str(imported.id) for item in task_files["available"])


def test_import_url_rejects_empty_and_oversized_responses(
    db_session: Session, monkeypatch
) -> None:
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, port, type=0: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))
        ],
    )

    empty_transport = httpx.MockTransport(
        lambda request: httpx.Response(
            200,
            headers={"content-type": "text/html"},
            text="<html><body><div id='root'></div><script>app()</script></body></html>",
        )
    )
    with pytest.raises(UnprocessableError):
        import_url_file(
            db_session,
            url="https://example.com/spa",
            transport=empty_transport,
        )

    huge_transport = httpx.MockTransport(
        lambda request: httpx.Response(
            200,
            headers={"content-type": "text/plain"},
            content=b"a" * (url_importer.MAX_HTML_BYTES + 128),
        )
    )
    with pytest.raises(PayloadTooLargeError):
        import_url_file(
            db_session,
            url="https://example.com/huge.txt",
            transport=huge_transport,
        )


def test_import_url_endpoint_blocks_ssrf_with_422(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/files/import-url",
        json={"url": "http://127.0.0.1:8090/internal"},
    )
    assert resp.status_code == 422
