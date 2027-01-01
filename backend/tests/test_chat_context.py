from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from app.modules.conversation.chat_context import build_file_context
from app.modules.file.models import File, ProjectFile
from app.modules.ocr import repository as ocr_repository
from app.modules.project.models import Project
from app.modules.task.models import Task


def _file(name: str, updated: datetime) -> File:
    return File(
        filename=name,
        storage_key=f"objects/test/{uuid.uuid4().hex}.md",
        file_type="md",
        mime_type="text/markdown",
        size=10,
        content_hash=uuid.uuid4().hex * 2,
        created_at=updated,
        updated_at=updated,
    )


def test_chat_context_uses_page_text_and_builds_citations(
    db_session, workspace
) -> None:
    now = datetime.now(timezone.utc)
    pdf = File(
        filename="manual.pdf",
        storage_key=f"objects/test/{uuid.uuid4().hex}.pdf",
        file_type="pdf",
        mime_type="application/pdf",
        size=3 * 1024 * 1024,
        content_hash=uuid.uuid4().hex * 2,
        created_at=now,
        updated_at=now,
    )
    project = Project(workspace_id=workspace.id, name="OCR")
    db_session.add_all([pdf, project])
    db_session.flush()
    db_session.add(ProjectFile(project_id=project.id, file_id=pdf.id))
    task = Task(
        workspace_id=workspace.id, project_id=project.id, title="OCR task"
    )
    db_session.add(task)
    ocr_repository.add_page(
        db_session,
        file_id=pdf.id,
        page_no=1,
        text="第一页正文",
        text_source="ocr",
    )
    ocr_repository.add_page(
        db_session,
        file_id=pdf.id,
        page_no=2,
        text="第二页正文",
        text_source="ocr",
    )
    db_session.commit()
    db_session.refresh(task)

    context = build_file_context(db_session, task)
    assert context is not None
    assert "--- 第 1 页 ---" in context.text
    assert "--- 第 2 页 ---" in context.text
    assert context.citations == [
        {"file_id": str(pdf.id), "filename": "manual.pdf", "page_no": 1},
        {"file_id": str(pdf.id), "filename": "manual.pdf", "page_no": 2},
    ]


def test_chat_context_orders_newest_files_first(db_session, workspace) -> None:
    now = datetime.now(timezone.utc)
    old = _file("old.md", now - timedelta(days=2))
    new = _file("new.md", now)
    project = Project(workspace_id=workspace.id, name="Recency")
    db_session.add_all([old, new, project])
    db_session.flush()
    db_session.add_all(
        [
            ProjectFile(project_id=project.id, file_id=old.id),
            ProjectFile(project_id=project.id, file_id=new.id),
        ]
    )
    task = Task(
        workspace_id=workspace.id, project_id=project.id, title="Recency task"
    )
    db_session.add(task)
    db_session.commit()
    db_session.refresh(task)

    context = build_file_context(db_session, task)
    assert context is not None
    assert context.text.index("new.md") < context.text.index("old.md")
    assert "优先参考最近更新" in context.text


def test_chat_context_reads_full_article(
    monkeypatch, db_session, workspace
) -> None:
    now = datetime.now(timezone.utc)
    article = "# 长文章\n" + ("正文内容。" * 3_000) + "\nTAIL-MARKER"
    file = _file("article.md", now)
    file.size = len(article.encode())
    project = Project(workspace_id=workspace.id, name="Full article")
    db_session.add_all([file, project])
    db_session.flush()
    db_session.add(ProjectFile(project_id=project.id, file_id=file.id))
    task = Task(
        workspace_id=workspace.id, project_id=project.id, title="Read all"
    )
    db_session.add(task)
    db_session.commit()
    db_session.refresh(task)

    monkeypatch.setattr(
        "app.modules.conversation.chat_context._read_excerpt",
        lambda storage, file_row: article,
    )
    context = build_file_context(db_session, task)
    assert context is not None
    assert "TAIL-MARKER" in context.text
    assert "已截断" not in context.text
    assert context.files[0]["status"] == "included"


def test_chat_context_uses_full_chunks_for_small_indexed_file(
    db_session, workspace
) -> None:
    from app.modules.rag import repository as rag_repository

    now = datetime.now(timezone.utc)
    roadmap = _file("ROADMAP.md", now)
    project = Project(workspace_id=workspace.id, name="SmallIndexed")
    db_session.add_all([roadmap, project])
    db_session.flush()
    db_session.add(ProjectFile(project_id=project.id, file_id=roadmap.id))
    task = Task(
        workspace_id=workspace.id, project_id=project.id, title="Roadmap QA"
    )
    db_session.add(task)
    db_session.flush()

    chunks = []
    for idx, body in enumerate(("阶段一：工作台基座。", "阶段二：引用定位。", "阶段三：MCP 扩展。")):
        chunks.append(
            rag_repository.add_chunk(
                db_session,
                file_id=roadmap.id,
                chunk_index=idx,
                page_start=1,
                page_end=1,
                text=body,
                char_count=len(body),
                content_hash=f"hash-{idx}",
                heading_path=f"路线图 > 第 {idx + 1} 部分",
                block_type="paragraph",
            )
        )
    db_session.commit()
    db_session.refresh(task)

    context = build_file_context(db_session, task, query="阶段二做了什么？")
    assert context is not None
    assert context.kind == "full_chunks"
    assert "[S1]" in context.text
    assert "[S2]" in context.text
    assert "[S3]" in context.text
    assert len(context.citations) == 3
    assert context.citations[1]["source_id"] == "S2"
    assert context.citations[1]["chunk_id"] == str(chunks[1].id)
    assert context.citations[1]["heading_path"] == "路线图 > 第 2 部分"


def test_chat_context_mixed_indexed_and_unindexed_falls_back_without_dropping(
    monkeypatch, db_session, workspace
) -> None:
    from app.modules.rag import repository as rag_repository

    now = datetime.now(timezone.utc)
    indexed = _file("indexed.md", now)
    unindexed = _file("unindexed.md", now - timedelta(minutes=5))
    project = Project(workspace_id=workspace.id, name="Mixed")
    db_session.add_all([indexed, unindexed, project])
    db_session.flush()
    db_session.add_all(
        [
            ProjectFile(project_id=project.id, file_id=indexed.id),
            ProjectFile(project_id=project.id, file_id=unindexed.id),
        ]
    )
    task = Task(
        workspace_id=workspace.id, project_id=project.id, title="Mixed files"
    )
    db_session.add(task)
    db_session.flush()
    rag_repository.add_chunk(
        db_session,
        file_id=indexed.id,
        chunk_index=0,
        page_start=1,
        page_end=1,
        text="已索引内容",
        char_count=5,
        content_hash="h-indexed",
    )
    db_session.commit()
    db_session.refresh(task)

    monkeypatch.setattr(
        "app.modules.conversation.chat_context._read_excerpt",
        lambda storage, file_row: (
            "来自已索引文件的原文"
            if file_row.id == indexed.id
            else "来自未索引文件的原文"
        ),
    )

    context = build_file_context(db_session, task, query="比较两个文件")
    assert context is not None
    assert context.kind == "full_text"
    assert "来自已索引文件的原文" in context.text
    assert "来自未索引文件的原文" in context.text


def _seed_indexed_pdf_with_chunks(
    db_session, workspace, *, chunk_count: int = 24
):
    from app.modules.rag import repository as rag_repository
    from app.modules.rag.retriever import RetrievedChunk

    now = datetime.now(timezone.utc)
    pdf = File(
        filename="handbook.pdf",
        storage_key=f"objects/test/{uuid.uuid4().hex}.pdf",
        file_type="pdf",
        mime_type="application/pdf",
        size=2 * 1024 * 1024,
        content_hash=uuid.uuid4().hex * 2,
        created_at=now - timedelta(hours=1),
        updated_at=now - timedelta(hours=1),
    )
    project = Project(workspace_id=workspace.id, name="MixedRAG")
    db_session.add_all([pdf, project])
    db_session.flush()
    db_session.add(ProjectFile(project_id=project.id, file_id=pdf.id))
    task = Task(
        workspace_id=workspace.id, project_id=project.id, title="Mixed RAG task"
    )
    db_session.add(task)
    db_session.flush()

    chunks = []
    for idx in range(chunk_count):
        body = f"手册第 {idx + 1} 节规定：年度预算上限为 {100 + idx} 万元。"
        chunks.append(
            rag_repository.add_chunk(
                db_session,
                file_id=pdf.id,
                chunk_index=idx,
                page_start=idx + 1,
                page_end=idx + 1,
                text=body,
                char_count=len(body),
                content_hash=f"rag-hash-{idx}",
                heading_path=f"第 {idx + 1} 章",
                block_type="paragraph",
            )
        )
    db_session.commit()
    db_session.refresh(task)

    def _fake_retrieve_many(session, file_ids, queries, **kwargs):
        return [
            RetrievedChunk(
                chunk=chunks[0],
                vector_score=0.95,
                keyword_score=0.8,
                rrf_score=0.9,
            ),
            RetrievedChunk(
                chunk=chunks[1],
                vector_score=0.88,
                keyword_score=0.7,
                rrf_score=0.82,
            ),
        ]

    return project, task, pdf, chunks, _fake_retrieve_many


def test_rag_preserves_temporary_attachment_sync_and_async(
    monkeypatch, db_session, session_factory, workspace
) -> None:
    import asyncio

    from app.modules.conversation.chat_context import build_file_context_async
    from app.modules.conversation.citations import citation_status, extract_citations

    _project, task, pdf, _chunks, fake_retrieve = _seed_indexed_pdf_with_chunks(
        db_session, workspace
    )
    now = datetime.now(timezone.utc)
    temp_file = File(
        filename="urgent-addendum.md",
        storage_key=f"objects/test/{uuid.uuid4().hex}.md",
        file_type="md",
        mime_type="text/markdown",
        size=128,
        content_hash=uuid.uuid4().hex * 2,
        is_temporary=True,
        owner_task_id=task.id,
        created_at=now,
        updated_at=now,
    )
    db_session.add(temp_file)
    db_session.commit()

    monkeypatch.setattr("app.modules.rag.context.retrieve_many", fake_retrieve)
    monkeypatch.setattr(
        "app.modules.conversation.chat_context._read_excerpt",
        lambda storage, file_row: (
            "--- 第 1 页 ---\n临时补充条款：Q4 新增 30 万元专项预算。\n"
            "--- 第 2 页 ---\n审批人：财务总监。"
        ),
    )

    # 1) Sync path
    sync_ctx = build_file_context(
        db_session,
        task,
        extra_file_ids=[str(temp_file.id)],
        query="年度预算和临时补充条款是什么？",
    )
    assert sync_ctx is not None
    assert sync_ctx.kind == "rag"
    assert "手册第 1 节规定" in sync_ctx.text
    assert "临时补充条款：Q4 新增 30 万元专项预算" in sync_ctx.text
    assert "未索引的补充资料" in sync_ctx.text

    temp_citation = next(
        c for c in sync_ctx.citations if c["file_id"] == str(temp_file.id) and c.get("source_id")
    )
    temp_sid = temp_citation["source_id"]
    assert temp_sid.startswith("S")
    assert temp_sid != "S1"

    answer = f"基础预算见 [S1]，临时补充见 [{temp_sid}]，审批信息见 [urgent-addendum.md p.2]。"
    extracted = extract_citations(answer, sync_ctx)
    extracted_file_ids = {item["file_id"] for item in extracted}
    assert str(pdf.id) in extracted_file_ids
    assert str(temp_file.id) in extracted_file_ids
    assert citation_status(answer, sync_ctx)["status"] == "grounded"

    file_records = {item["file_id"]: item for item in sync_ctx.files}
    assert str(pdf.id) in file_records
    assert file_records[str(temp_file.id)]["source"] == "temporary"
    assert file_records[str(temp_file.id)]["status"] == "included"

    # 2) Async path with session_factory (worker thread RAG + off-loop file parse)
    async_ctx = asyncio.run(
        build_file_context_async(
            db_session,
            task,
            extra_file_ids=[str(temp_file.id)],
            query="年度预算和临时补充条款是什么？",
            session_factory=session_factory,
        )
    )
    assert async_ctx is not None
    assert async_ctx.kind == "rag"
    assert "手册第 1 节规定" in async_ctx.text
    assert "临时补充条款：Q4 新增 30 万元专项预算" in async_ctx.text
    assert citation_status(answer, async_ctx)["status"] == "grounded"
    assert any(
        item["file_id"] == str(temp_file.id) and item["status"] == "included"
        for item in async_ctx.files
    )


def test_rag_preserves_skill_attachment_and_citations(
    monkeypatch, db_session, workspace
) -> None:
    from app.modules.conversation.citations import citation_status, extract_citations
    from app.modules.skill import service as skill_service

    _project, task, pdf, _chunks, fake_retrieve = _seed_indexed_pdf_with_chunks(
        db_session, workspace
    )
    now = datetime.now(timezone.utc)
    skill = skill_service.create_skill(
        db_session,
        name="预算审计 Skill",
        description="审计模板",
        instruction="按模板审计。",
    )
    asset = _file("audit-rubric.md", now)
    db_session.add(asset)
    db_session.commit()
    skill_service.add_skill_file(
        db_session, skill, asset, path="templates/audit-rubric.md"
    )

    monkeypatch.setattr("app.modules.rag.context.retrieve_many", fake_retrieve)
    monkeypatch.setattr(
        "app.modules.conversation.chat_context._read_excerpt",
        lambda storage, file_row: "审计清单第一条：核对资本性支出阈值。",
    )

    ctx = build_file_context(
        db_session, task, skill=skill, query="按审计模板核对预算"
    )
    assert ctx is not None
    assert ctx.kind == "rag"
    assert "手册第 1 节规定" in ctx.text
    assert "审计清单第一条：核对资本性支出阈值" in ctx.text
    assert "templates/audit-rubric.md" in ctx.text

    asset_citation = next(
        c for c in ctx.citations if c["file_id"] == str(asset.id) and c.get("source_id")
    )
    answer = f"依据 [S1] 与 [{asset_citation['source_id']}] 完成审计。"
    extracted = extract_citations(answer, ctx)
    assert {c["file_id"] for c in extracted} == {str(pdf.id), str(asset.id)}
    assert citation_status(answer, ctx)["status"] == "grounded"
    assert any(
        f["file_id"] == str(asset.id)
        and f["source"] == "skill_asset"
        and f["status"] == "included"
        for f in ctx.files
    )


def test_rag_preserves_unindexed_project_file_with_priority_order(
    monkeypatch, db_session, workspace
) -> None:
    from app.modules.skill import service as skill_service

    project, task, _pdf, _chunks, fake_retrieve = _seed_indexed_pdf_with_chunks(
        db_session, workspace
    )
    now = datetime.now(timezone.utc)
    unindexed_project_file = _file("draft-plan.md", now - timedelta(minutes=2))
    temp_file = File(
        filename="temp-note.md",
        storage_key=f"objects/test/{uuid.uuid4().hex}.md",
        file_type="md",
        mime_type="text/markdown",
        size=64,
        content_hash=uuid.uuid4().hex * 2,
        is_temporary=True,
        owner_task_id=task.id,
        created_at=now - timedelta(minutes=5),
        updated_at=now - timedelta(minutes=5),
    )
    skill = skill_service.create_skill(
        db_session,
        name="优先级测试 Skill",
        description="desc",
        instruction="inst",
    )
    skill_asset = _file("guide.md", now - timedelta(minutes=10))
    db_session.add_all([unindexed_project_file, temp_file, skill_asset])
    db_session.flush()
    db_session.add(
        ProjectFile(project_id=project.id, file_id=unindexed_project_file.id)
    )
    db_session.commit()
    skill_service.add_skill_file(db_session, skill, skill_asset, path="ref/guide.md")

    monkeypatch.setattr("app.modules.rag.context.retrieve_many", fake_retrieve)
    monkeypatch.setattr(
        "app.modules.conversation.chat_context._read_excerpt",
        lambda storage, file_row: f"BODY::{file_row.filename}",
    )

    ctx = build_file_context(
        db_session,
        task,
        skill=skill,
        extra_file_ids=[str(temp_file.id)],
        query="综合分析全部资料",
    )
    assert ctx is not None
    assert ctx.kind == "rag"
    assert "BODY::temp-note.md" in ctx.text
    assert "BODY::guide.md" in ctx.text
    assert "BODY::draft-plan.md" in ctx.text
    # Priority: temporary -> skill_asset -> unindexed project file
    assert (
        ctx.text.index("BODY::temp-note.md")
        < ctx.text.index("BODY::guide.md")
        < ctx.text.index("BODY::draft-plan.md")
    )


def test_rag_with_oversized_unindexed_file_reports_explicit_notice_and_degraded(
    monkeypatch, db_session, workspace
) -> None:
    project, task, _pdf, _chunks, fake_retrieve = _seed_indexed_pdf_with_chunks(
        db_session, workspace
    )
    now = datetime.now(timezone.utc)
    huge_file = File(
        filename="huge-appendix.pdf",
        storage_key=f"objects/test/{uuid.uuid4().hex}.pdf",
        file_type="pdf",
        mime_type="application/pdf",
        size=12 * 1024 * 1024,
        content_hash=uuid.uuid4().hex * 2,
        created_at=now,
        updated_at=now,
    )
    db_session.add(huge_file)
    db_session.flush()
    db_session.add(ProjectFile(project_id=project.id, file_id=huge_file.id))
    db_session.commit()

    read_called = False

    def _should_not_read(storage, file_row):
        nonlocal read_called
        read_called = True
        return "should not happen"

    monkeypatch.setattr("app.modules.rag.context.retrieve_many", fake_retrieve)
    monkeypatch.setattr(
        "app.modules.conversation.chat_context._read_excerpt",
        _should_not_read,
    )

    ctx = build_file_context(db_session, task, query="预算和超大附件内容")
    assert ctx is not None
    assert ctx.kind == "rag"
    assert read_called is False
    assert "huge-appendix.pdf" in ctx.text
    assert "read_task_file" in ctx.text
    assert ctx.degraded_reason is not None
    assert "huge-appendix.pdf" in ctx.degraded_reason
    skipped = next(f for f in ctx.files if f["file_id"] == str(huge_file.id))
    assert skipped["status"] == "skipped"
    assert skipped["reason"] == "too_large"
