"""RAG 分片器测试；需要先安装 langchain-text-splitters。"""

from __future__ import annotations

import pytest

from app.modules.rag.chunker import split_pages

pytest.importorskip("langchain_text_splitters")


def test_split_pages_preserves_page_numbers_and_order() -> None:
    pages = [
        (1, "第一页第一段。" * 80),
        (2, ""),
        (3, "第三页课程安排：高等数学、大学英语、计算机导论。" * 40),
    ]
    chunks = split_pages(pages, chunk_size=300, chunk_overlap=40)

    assert chunks
    assert [chunk.chunk_index for chunk in chunks] == list(
        range(len(chunks))
    )
    assert {chunk.page_no for chunk in chunks} == {1, 3}
    assert all(chunk.page_start == chunk.page_no for chunk in chunks)
    assert all(chunk.page_end == chunk.page_no for chunk in chunks)
    assert all(chunk.text.strip() for chunk in chunks)
    assert all(chunk.char_count == len(chunk.text) for chunk in chunks)


def test_split_pages_skips_blank_pages() -> None:
    chunks = split_pages(
        [(1, "  \n\n "), (2, "有效内容")],
        chunk_size=100,
        chunk_overlap=0,
    )
    assert len(chunks) == 1
    assert chunks[0].page_no == 2
    assert chunks[0].text == "有效内容"


def test_split_pages_rejects_invalid_overlap() -> None:
    with pytest.raises(ValueError):
        split_pages([(1, "内容")], chunk_size=100, chunk_overlap=100)


def test_table_page_uses_larger_chunk() -> None:
    table = "\n".join(
        f"JS1000{i:02d} 课程{i} 3 48 3 1 必修" for i in range(1, 20)
    )
    chunks = split_pages(
        [(1, table)],
        chunk_size=300,
        chunk_overlap=20,
        table_chunk_size=2_000,
    )
    assert len(chunks) == 1
    assert chunks[0].page_no == 1
    assert len(chunks[0].text) > 300
