# 模块职责：切片治理（HITL）：查看、编辑重嵌入、QA 补丁、删除。
# 对外函数：
# - list_chunks(session, file_id, *, offset, limit, kind)：分页查看切片。
# - update_chunk(session, chunk, text, *, client)：编辑后同步重嵌入。
# - create_qa_chunk(session, file, *, question, answer, *, client)：人工 QA 补丁。
# - delete_chunk(session, chunk)：删除切片（向量随外键级联清理）。
# 规则：
# - 先嵌入、后写入：嵌入失败时整条修改回滚，显式返回错误，不留下「文本已改但向量是旧的」；
# - 人工编辑的自动切片 is_manual=true，重索引不会被删除；
# - QA 补丁索引从 1,000,000 起，与自动切片编号隔离。
from __future__ import annotations

import hashlib

from sqlalchemy.orm import Session

from app.modules.file.models import File
from app.modules.rag import repository
from app.modules.rag.embeddings import EmbeddingClient, EmbeddingConfig
from app.modules.rag.models import FileChunk
from app.shared.exceptions import NotFoundError, ProviderError, UnprocessableError

MAX_CHUNK_CHARS = 20_000
MAX_QUESTION_CHARS = 1_000
MAX_ANSWER_CHARS = 5_000


def _content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _embed_one(client: EmbeddingClient, text: str) -> list[float]:
    vectors = client.embed_texts([text])
    if len(vectors) != 1:
        raise ProviderError("Embedding 返回数量与输入不一致")
    return vectors[0]


def _ensure_client(client: EmbeddingClient | None) -> tuple[EmbeddingClient, bool]:
    if client is not None:
        return client, False
    return EmbeddingClient(), True


def list_chunks(
    session: Session,
    file_id,
    *,
    offset: int = 0,
    limit: int = 50,
    kind: str | None = None,
) -> tuple[int, list[FileChunk]]:
    return repository.list_chunks_page(
        session, file_id, offset=offset, limit=limit, kind=kind
    )


def get_chunk(session: Session, file_id, chunk_id) -> FileChunk:
    chunk = repository.get_chunk(session, file_id, chunk_id)
    if chunk is None:
        raise NotFoundError(
            "切片不存在",
            details={"file_id": str(file_id), "chunk_id": str(chunk_id)},
        )
    return chunk


def get_chunk_position(session: Session, chunk: FileChunk) -> int:
    return repository.get_chunk_position(session, chunk.file_id, chunk.chunk_index)


def update_chunk(
    session: Session,
    chunk: FileChunk,
    text: str,
    *,
    client: EmbeddingClient | None = None,
) -> FileChunk:
    """编辑切片文本并同步重嵌入；失败则不改任何数据。"""
    cleaned = text.strip()
    if not cleaned:
        raise UnprocessableError("切片内容不能为空")
    if len(cleaned) > MAX_CHUNK_CHARS:
        raise UnprocessableError(
            "切片内容过长",
            details={"max_chars": MAX_CHUNK_CHARS, "actual": len(cleaned)},
        )

    client, owns = _ensure_client(client)
    try:
        vector = _embed_one(client, cleaned)
    finally:
        if owns:
            client.close()

    model = (
        EmbeddingConfig.from_settings().model
        if owns
        else (
            getattr(getattr(client, "config", None), "model", None)
            or EmbeddingConfig.from_settings().model
        )
    )
    # 编辑过的自动切片移入人工编号区间：重索引会重建 0..N-1 的自动切片，
    # 若保留原编号会与 UNIQUE(file_id, chunk_index) 冲突。
    if chunk.chunk_index < repository.MANUAL_INDEX_BASE:
        chunk.chunk_index = repository.next_manual_index(session, chunk.file_id)
    chunk.text = cleaned
    chunk.char_count = len(cleaned)
    chunk.content_hash = _content_hash(cleaned)
    chunk.is_manual = True
    repository.upsert_embedding(
        session, chunk_id=chunk.id, model=model, vector=vector
    )
    session.commit()
    session.refresh(chunk)
    return chunk


def create_qa_chunk(
    session: Session,
    file_row: File,
    *,
    question: str,
    answer: str,
    client: EmbeddingClient | None = None,
) -> FileChunk:
    """人工 QA 补丁：作为独立切片参与召回，重索引时永久保留。"""
    cleaned_question = question.strip()
    cleaned_answer = answer.strip()
    if not cleaned_question or not cleaned_answer:
        raise UnprocessableError("问题与答案都不能为空")
    if len(cleaned_question) > MAX_QUESTION_CHARS:
        raise UnprocessableError(
            "问题过长", details={"max_chars": MAX_QUESTION_CHARS}
        )
    if len(cleaned_answer) > MAX_ANSWER_CHARS:
        raise UnprocessableError(
            "答案过长", details={"max_chars": MAX_ANSWER_CHARS}
        )

    text = f"Q: {cleaned_question}\nA: {cleaned_answer}"
    client, owns = _ensure_client(client)
    try:
        vector = _embed_one(client, text)
    finally:
        if owns:
            client.close()

    model = (
        EmbeddingConfig.from_settings().model
        if owns
        else (
            getattr(getattr(client, "config", None), "model", None)
            or EmbeddingConfig.from_settings().model
        )
    )
    chunk = repository.add_chunk(
        session,
        file_id=file_row.id,
        chunk_index=repository.next_manual_index(session, file_row.id),
        page_start=1,
        page_end=1,
        text=text,
        char_count=len(text),
        content_hash=_content_hash(text),
        heading_path=None,
        block_type="paragraph",
        chunk_kind="qa",
        is_manual=True,
    )
    repository.add_embedding(
        session, chunk_id=chunk.id, model=model, vector=vector
    )
    session.commit()
    session.refresh(chunk)
    return chunk


def delete_chunk(session: Session, chunk: FileChunk) -> None:
    session.delete(chunk)
    session.commit()
