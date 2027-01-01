"""v0.9.2: Custom providers, runtime Embedding/OCR config, diagnostics, global search & RAG heading fixes."""

from __future__ import annotations

import hashlib
import json
import uuid

import httpx
from fastapi.testclient import TestClient

from app.modules.model import config as provider_config
from app.modules.rag import repository as rag_repo
from app.modules.rag.embeddings import EmbeddingClient, EmbeddingConfig
from app.modules.rag.markdown_blocks import parse_markdown_pages
from app.modules.rag.query import build_retrieval_queries
from app.modules.rag.retriever import retrieve_many
from app.modules.file.models import File


def test_custom_openai_provider_crud_and_templates(client: TestClient) -> None:
    tpls = client.get("/api/v1/providers/templates")
    assert tpls.status_code == 200
    names = {item["name"] for item in tpls.json()}
    assert {"siliconflow", "openrouter", "dashscope"}.issubset(names)

    # Built-in provider cannot be deleted.
    bad_del = client.delete("/api/v1/providers/openai")
    assert bad_del.status_code == 422

    # Create custom provider.
    created = client.post(
        "/api/v1/providers",
        json={
            "name": "my-vllm",
            "label": "本地 vLLM",
            "base_url": "http://127.0.0.1:8000/v1",
            "api_key": "sk-test-secret-1234",
            "models": ["qwen-7b"],
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["name"] == "my-vllm"
    assert body["is_builtin"] is False
    assert body["masked_key"].endswith("1234")
    assert "sk-test-secret" not in body["masked_key"]

    # Set as global default and then delete -> default clears cleanly.
    default_resp = client.put(
        "/api/v1/models/default",
        json={"provider": "my-vllm", "model": "qwen-7b"},
    )
    assert default_resp.status_code == 200
    deleted = client.delete("/api/v1/providers/my-vllm")
    assert deleted.status_code == 204
    assert provider_config.get_default_model()["explicit"] is False


def test_embedding_client_openai_protocol() -> None:
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("authorization")
        seen["payload"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={
                "data": [
                    {"index": 1, "embedding": [0.0, 1.0]},
                    {"index": 0, "embedding": [1.0, 0.0]},
                ]
            },
        )

    client = EmbeddingClient(
        EmbeddingConfig(
            base_url="https://api.siliconflow.cn/v1",
            model="BAAI/bge-m3",
            protocol="openai",
            api_key="sk-emb-123",
        ),
        transport=httpx.MockTransport(handler),
    )
    try:
        vectors = client.embed_texts(["first", "second"])
    finally:
        client.close()

    assert seen["url"] == "https://api.siliconflow.cn/v1/embeddings"
    assert seen["auth"] == "Bearer sk-emb-123"
    assert seen["payload"]["model"] == "BAAI/bge-m3"
    assert vectors == [[1.0, 0.0], [0.0, 1.0]]


def test_runtime_services_api_and_diagnostics(client: TestClient, monkeypatch) -> None:
    resp = client.get("/api/v1/settings/services")
    assert resp.status_code == 200
    assert resp.json()["embedding"]["protocol"] == "ollama"

    updated = client.put(
        "/api/v1/settings/services",
        json={
            "embedding": {
                "protocol": "openai",
                "base_url": "https://api.siliconflow.cn/v1",
                "model": "BAAI/bge-m3",
                "api_key": "sk-cloud-emb",
            },
            "ocr": {"enabled": False},
        },
    )
    assert updated.status_code == 200, updated.text
    body = updated.json()
    assert body["embedding"]["protocol"] == "openai"
    assert body["embedding"]["has_key"] is True
    assert "sk-cloud-emb" not in body["embedding"]["masked_key"]
    assert body["embedding_changed"] is True
    assert body["ocr"]["enabled"] is False

    diag = client.get("/api/v1/health/diagnostics")
    assert diag.status_code == 200
    checks = {item["key"]: item for item in diag.json()["checks"]}
    assert checks["database"]["status"] == "ok"
    assert checks["ocr"]["status"] == "disabled"
    assert {"default_model", "embedding", "mcp"}.issubset(checks.keys())


def test_diagnostics_succeeds_with_configured_mcp_servers(client: TestClient) -> None:
    from app.modules.mcp import service as mcp_service
    from app.modules.mcp.schemas import McpServerCreate

    mcp_service.create_server(
        McpServerCreate(
            name="Enabled Connector",
            transport="streamable_http",
            url="http://127.0.0.1:9911/mcp",
            enabled=True,
        )
    )
    mcp_service.create_server(
        McpServerCreate(
            name="Disabled Connector",
            transport="streamable_http",
            url="http://127.0.0.1:9912/mcp",
            enabled=False,
        )
    )

    diag = client.get("/api/v1/health/diagnostics")
    assert diag.status_code == 200, diag.text
    checks = {item["key"]: item for item in diag.json()["checks"]}
    assert checks["mcp"]["status"] == "ok"
    assert "1 / 2" in checks["mcp"]["message"]


def test_markdown_blocks_inherits_toc_and_plain_headings_across_table_pages() -> None:
    pages = [
        (1, "“计算机科学与技术”专业培养方案\n\n基本学制四年。"),
        (2, "JS100101 课程A 3 48\nJS100102 课程B 4 64\nJS100103 课程C 2 32\nJS100104 课程D 2 32\nJS100105 课程E 2 32"),
        (3, "正文续页，没有标题。"),
    ]
    blocks = parse_markdown_pages(
        pages,
        table_page_detector=lambda txt: txt.count("JS100") >= 2,
    )
    content_blocks = [b for b in blocks if b.type != "heading"]
    assert all(
        b.heading_path == "“计算机科学与技术”专业培养方案" for b in content_blocks
    )

    toc_blocks = parse_markdown_pages(
        [(10, "无标题正文"), (11, "跨页内容")],
        page_headings={10: "第一章 总则 > 1.1 适用范围"},
    )
    assert toc_blocks[0].heading_path == "第一章 总则 > 1.1 适用范围"
    assert toc_blocks[1].heading_path == "第一章 总则 > 1.1 适用范围"


def test_conditional_multihop_split_and_global_search_lexical_fallback(
    client: TestClient, db_session, monkeypatch
) -> None:
    queries = build_retrieval_queries(
        "如果员工未提前申请加班，还能领取调休补贴吗？", []
    )
    assert len(queries) == 3

    file_row = File(
        filename="policy.md",
        storage_key=f"objects/test/{uuid.uuid4().hex}.md",
        file_type="md",
        mime_type="text/markdown",
        size=100,
        content_hash=uuid.uuid4().hex * 2,
    )
    db_session.add(file_row)
    db_session.flush()
    chunk_text = "年休假需要提前五个工作日提出书面申请。"
    rag_repo.add_chunk(
        db_session,
        file_id=file_row.id,
        chunk_index=0,
        page_start=4,
        page_end=4,
        text=chunk_text,
        char_count=len(chunk_text),
        content_hash=hashlib.sha256(chunk_text.encode("utf-8")).hexdigest(),
        heading_path="考勤制度",
    )
    db_session.commit()

    def _fail_embed(self, texts):
        from app.shared.exceptions import ProviderError

        raise ProviderError("connection refused")

    monkeypatch.setattr(EmbeddingClient, "embed_texts", _fail_embed)
    res = client.post("/api/v1/rag/search", json={"query": "年休假申请", "limit": 5})
    assert res.status_code == 200, res.text
    payload = res.json()
    assert payload["mode"] == "lexical_fallback"
    assert payload["degraded_reason"]
    assert payload["total"] == 1
    assert payload["items"][0]["filename"] == "policy.md"
    assert payload["items"][0]["heading_path"] == "考勤制度"
    assert payload["items"][0]["page_start"] == 4


def test_retrieve_many_enforces_per_subquery_quota(db_session) -> None:
    file_row = File(
        filename="multi.md",
        storage_key=f"objects/test/{uuid.uuid4().hex}.md",
        file_type="md",
        mime_type="text/markdown",
        size=100,
        content_hash=uuid.uuid4().hex * 2,
    )
    db_session.add(file_row)
    db_session.flush()
    vectors = [
        [1.0, 0.0],
        [0.99, 0.01],
        [0.98, 0.02],
        [0.97, 0.03],
        [0.0, 1.0],
        [0.01, 0.99],
    ]
    for idx, vec in enumerate(vectors):
        chunk_text = f"chunk {idx}"
        chunk = rag_repo.add_chunk(
            db_session,
            file_id=file_row.id,
            chunk_index=idx,
            page_start=idx + 1,
            page_end=idx + 1,
            text=chunk_text,
            char_count=len(chunk_text),
            content_hash=hashlib.sha256(chunk_text.encode("utf-8")).hexdigest(),
        )
        rag_repo.add_embedding(
            db_session,
            chunk_id=chunk.id,
            model="fake-emb",
            vector=vec,
        )
    db_session.commit()

    class _FakeClient:
        config = EmbeddingConfig(model="fake-emb")

        def embed_texts(self, texts):
            return [[1.0, 0.0], [0.0, 1.0]]

    results = retrieve_many(
        db_session,
        [file_row.id],
        ["topic A", "topic B"],
        client=_FakeClient(),
        top_k=4,
    )
    pages = {r.chunk.page_start for r in results}
    assert 5 in pages or 6 in pages
    assert 1 in pages
