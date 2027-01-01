"""结构优先 + 递归兜底分块测试。"""

from __future__ import annotations

import hashlib
import re

import pytest

from app.modules.rag.chunker import split_pages
from app.modules.rag.markdown_blocks import (
    BLOCK_CODE,
    BLOCK_MATH,
    BLOCK_PARAGRAPH,
    BLOCK_TABLE,
    parse_markdown_pages,
)
from app.modules.rag.structure_chunker import split_markdown

FENCE = chr(96) * 3


def _table(rows: int) -> str:
    lines = ["| 课程 | 学分 |", "| --- | --- |"]
    lines += [f"| 课程{i} | {i % 5 + 1} |" for i in range(rows)]
    return "\n".join(lines)


def test_short_paragraphs_are_packed_to_target() -> None:
    paragraph = "段落内容。" * 20
    text = "\n\n".join([paragraph] * 6)

    drafts = split_markdown([(1, text)], target=300, min_chars=0)

    assert len(drafts) >= 2
    assert all(len(draft.text) <= 300 for draft in drafts)
    assert sum(draft.text.count("段落内容。") for draft in drafts) == 120


def test_long_paragraph_splits_at_sentence_boundary() -> None:
    text = "这是一个句子。" * 500

    drafts = split_markdown([(1, text)], target=800, min_chars=0)

    assert drafts
    assert all(len(draft.text) <= 800 for draft in drafts)
    # 句末标点层级切分：除最后一块外都应落在句号后。
    assert all(draft.text.endswith("。") for draft in drafts)
    assert "".join(draft.text for draft in drafts) == text


def test_table_is_not_split_below_hard_cap() -> None:
    table = _table(30)

    drafts = split_markdown([(1, table)], target=200, min_chars=0, hard_cap=4_000)

    assert len(drafts) == 1
    assert len(drafts[0].text) > 200
    assert drafts[0].block_type == "table"
    assert drafts[0].text.startswith("| 课程 | 学分 |")


def test_table_above_hard_cap_repeats_header_and_keeps_rows() -> None:
    table = _table(200)

    drafts = split_markdown([(1, table)], target=200, min_chars=0, hard_cap=600)

    assert len(drafts) > 1
    for draft in drafts:
        assert "| 课程 | 学分 |" in draft.text
        assert draft.text.startswith("*(表格续)*") is (draft is not drafts[0])
    assert sum(
        len(re.findall(r"\| 课程\d+ \|", draft.text)) for draft in drafts
    ) == 200


def test_pdf_table_page_splits_at_line_target() -> None:
    """PDF 表格页本质是文本行：按行切到目标大小，内容不丢。"""
    page = "\n".join(
        f"JS1000{i:02d} 课程{i} 3 48 3 1 必修" for i in range(60)
    )

    drafts = split_markdown(
        [(1, page)],
        target=800,
        min_chars=0,
        hard_cap=4_000,
        table_page_target=900,
    )

    assert len(drafts) > 1
    assert all(draft.block_type == "table_page" for draft in drafts)
    assert all(
        len(draft.text) <= 900 + len("*(表格续)*\n") for draft in drafts
    )
    assert sum(draft.text.count("JS1000") for draft in drafts) == 60


def test_markdown_table_stays_atomic_below_hard_cap() -> None:
    """真实 Markdown 表格仍按硬上限保护，不受表格页目标大小影响。"""
    table = "\n".join(
        ["| a | b |", "| --- | --- |"]
        + [f"| {index} | {index} |" for index in range(50)]
    )

    drafts = split_markdown(
        [(1, table)],
        target=800,
        min_chars=0,
        hard_cap=4_000,
        table_page_target=300,
    )

    assert len(drafts) == 1
    assert drafts[0].block_type == "table"


def test_code_block_is_not_split_below_hard_cap() -> None:
    code = FENCE + "\n" + "\n".join(f"line-{index}" for index in range(50)) + "\n" + FENCE

    drafts = split_markdown([(1, code)], target=100, min_chars=0, hard_cap=4_000)

    assert len(drafts) == 1
    assert drafts[0].text.startswith(FENCE)
    assert drafts[0].text.endswith(FENCE)
    assert drafts[0].block_type == "code"


def test_code_above_hard_cap_closes_each_fence() -> None:
    code = FENCE + "\n" + "\n".join(f"line-{index}" for index in range(200)) + "\n" + FENCE

    drafts = split_markdown([(1, code)], target=100, min_chars=0, hard_cap=300)

    assert len(drafts) > 1
    content_lines = 0
    for draft in drafts:
        text = draft.text
        if text.startswith("*(代码续)*"):
            text = text.split("\n", 1)[1]
        assert text.startswith(FENCE)
        assert text.endswith(FENCE)
        inner = text[len(FENCE) : -len(FENCE)].strip("\n")
        content_lines += len(inner.splitlines())
    assert content_lines == 200


def test_math_is_never_split_and_marked_oversized() -> None:
    math = "$$\n" + ("x = y + 1\n" * 500) + "$$"

    drafts = split_markdown([(1, math)], target=100, min_chars=0, hard_cap=500)

    assert len(drafts) == 1
    assert drafts[0].block_type == "math"
    assert drafts[0].oversized is True


def test_chunks_do_not_cross_heading_boundaries() -> None:
    text = (
        "# 第一章\n\n"
        + "甲内容。" * 100
        + "\n\n# 第二章\n\n"
        + "乙内容。" * 100
    )

    drafts = split_markdown([(1, text)], target=300, min_chars=0)

    first = [draft for draft in drafts if "甲内容" in draft.text]
    second = [draft for draft in drafts if "乙内容" in draft.text]
    assert first and second
    assert all(draft.heading_path == "第一章" for draft in first)
    assert all(draft.heading_path == "第二章" for draft in second)
    assert not any(
        "甲内容" in draft.text and "乙内容" in draft.text for draft in drafts
    )


def test_chunks_never_span_pages() -> None:
    """跨页合并会让 citation 指向错误页；短页必须保持独立切片。"""
    drafts = split_markdown(
        [(1, "第一页的短内容"), (2, "第二页的短内容")],
        target=800,
        min_chars=200,
    )

    assert [(draft.page_start, draft.page_end) for draft in drafts] == [
        (1, 1),
        (2, 2),
    ]
    assert "第一页的短内容" in drafts[0].text
    assert "第二页的短内容" in drafts[1].text


def test_page_span_char_count_and_hash() -> None:
    drafts = split_markdown([(3, "第三页内容。" * 50)], target=800, min_chars=0)

    assert drafts
    for draft in drafts:
        assert (draft.page_start, draft.page_end) == (3, 3)
        assert draft.char_count == len(draft.text)
        assert draft.content_hash == hashlib.sha256(
            draft.text.encode("utf-8")
        ).hexdigest()


def test_invalid_parameters_are_rejected() -> None:
    with pytest.raises(ValueError):
        split_markdown([(1, "内容")], target=0)
    with pytest.raises(ValueError):
        split_markdown([(1, "内容")], target=100, hard_cap=50)
    with pytest.raises(ValueError):
        split_markdown([(1, "内容")], target=100, overlap=100)


def test_compat_split_pages_keeps_legacy_contract() -> None:
    chunks = split_pages(
        [(1, "内容句子。" * 100), (2, "第二章内容。" * 100)],
        chunk_size=200,
        chunk_overlap=20,
    )

    assert chunks
    assert {chunk.page_no for chunk in chunks} == {1, 2}
    assert all(chunk.char_count == len(chunk.text) for chunk in chunks)
    assert [chunk.chunk_index for chunk in chunks] == list(range(len(chunks)))


def test_blockquote_chunk_normalizes_and_satisfies_db_constraint(db_session) -> None:
    """表格后紧跟独立引用块时，block_type 必须归一化到 FileChunk CHECK 约束允许值。"""
    import uuid

    from app.modules.file.models import File
    from app.modules.rag import repository as rag_repository

    md = (
        "# 演进路线\n\n"
        "## 阶段与版本总览\n\n"
        "| 版本 | 状态 |\n"
        "| --- | --- |\n"
        "| v0.7.0 | 开发中 |\n\n"
        "> **发版约定（v1.0.0 前）**：版本以本表为准，不强行在 GitHub 打 tag。"
    )
    drafts = split_markdown([(1, md)], target=800, min_chars=200)

    allowed = {"paragraph", "list", "table", "code", "math", "table_page", "mixed"}
    assert len(drafts) == 2
    assert {draft.block_type for draft in drafts} <= allowed
    assert drafts[0].block_type == "table"
    assert drafts[1].block_type == "paragraph"
    assert "发版约定" in drafts[1].text

    file_row = File(
        filename="ROADMAP.md",
        storage_key=f"objects/test/{uuid.uuid4().hex}.md",
        file_type="md",
        mime_type="text/markdown",
        size=len(md.encode("utf-8")),
        content_hash=uuid.uuid4().hex * 2,
    )
    db_session.add(file_row)
    db_session.flush()

    for draft in drafts:
        rag_repository.add_chunk(
            db_session,
            file_id=file_row.id,
            chunk_index=draft.chunk_index,
            page_start=draft.page_start,
            page_end=draft.page_end,
            text=draft.text,
            char_count=draft.char_count,
            content_hash=draft.content_hash,
            heading_path=draft.heading_path,
            block_type=draft.block_type,
        )
    db_session.commit()

    persisted = rag_repository.list_chunks(db_session, file_row.id)
    assert len(persisted) == 2
    assert [chunk.block_type for chunk in persisted] == ["table", "paragraph"]


def test_paragraph_flushes_before_table_without_blank_line() -> None:
    same_page = (
        "参数如下：\n"
        "| 名称 | 值 |\n"
        "| --- | --- |\n"
        "| timeout | 30 |\n"
        "表格说明结束。"
    )
    blocks = parse_markdown_pages([(1, same_page)])

    assert [b.type for b in blocks] == [BLOCK_PARAGRAPH, BLOCK_TABLE, BLOCK_PARAGRAPH]
    assert blocks[0].text == "参数如下："
    assert blocks[1].text == "| 名称 | 值 |\n| --- | --- |\n| timeout | 30 |"
    assert blocks[2].text == "表格说明结束。"
    assert [(b.page_start, b.page_end) for b in blocks] == [(1, 1), (1, 1), (1, 1)]

    cross_page = parse_markdown_pages(
        [
            (1, "参数如下：\n| 名称 | 值 |\n| --- | --- |\n| timeout | 30 |"),
            (2, "下一页说明。"),
        ]
    )
    assert [b.type for b in cross_page] == [
        BLOCK_PARAGRAPH,
        BLOCK_TABLE,
        BLOCK_PARAGRAPH,
    ]
    assert cross_page[0].text == "参数如下："
    assert cross_page[2].text == "下一页说明。"
    assert [(b.page_start, b.page_end) for b in cross_page] == [
        (1, 1),
        (1, 1),
        (2, 2),
    ]


def test_paragraph_flushes_before_code_block_without_blank_line() -> None:
    same_page = (
        "代码示例如下：\n"
        f"{FENCE}python\n"
        "x = 1\n"
        f"{FENCE}\n"
        "代码说明结束。"
    )
    blocks = parse_markdown_pages([(1, same_page)])

    assert [b.type for b in blocks] == [BLOCK_PARAGRAPH, BLOCK_CODE, BLOCK_PARAGRAPH]
    assert blocks[0].text == "代码示例如下："
    assert blocks[1].text == f"{FENCE}python\nx = 1\n{FENCE}"
    assert blocks[2].text == "代码说明结束。"
    assert [(b.page_start, b.page_end) for b in blocks] == [(1, 1), (1, 1), (1, 1)]

    cross_page = parse_markdown_pages(
        [
            (1, f"跨页代码前：\n{FENCE}python\nx = 1"),
            (2, f"y = 2\n{FENCE}\n跨页代码后。"),
        ]
    )
    assert [b.type for b in cross_page] == [
        BLOCK_PARAGRAPH,
        BLOCK_CODE,
        BLOCK_PARAGRAPH,
    ]
    assert cross_page[0].text == "跨页代码前："
    assert "x = 1" in cross_page[1].text and "y = 2" in cross_page[1].text
    assert cross_page[2].text == "跨页代码后。"
    assert [(b.page_start, b.page_end) for b in cross_page] == [
        (1, 1),
        (1, 2),
        (2, 2),
    ]


def test_paragraph_flushes_before_math_block_without_blank_line() -> None:
    same_page = (
        "公式如下：\n"
        "$$\n"
        "a^2 + b^2 = c^2\n"
        "$$\n"
        "公式说明结束。"
    )
    blocks = parse_markdown_pages([(1, same_page)])

    assert [b.type for b in blocks] == [BLOCK_PARAGRAPH, BLOCK_MATH, BLOCK_PARAGRAPH]
    assert blocks[0].text == "公式如下："
    assert blocks[1].text == "$$\na^2 + b^2 = c^2\n$$"
    assert blocks[2].text == "公式说明结束。"
    assert [(b.page_start, b.page_end) for b in blocks] == [(1, 1), (1, 1), (1, 1)]

    cross_page = parse_markdown_pages(
        [
            (1, "跨页公式前：\n$$\nx = 1"),
            (2, "y = x + 1\n$$\n跨页公式后。"),
        ]
    )
    assert [b.type for b in cross_page] == [
        BLOCK_PARAGRAPH,
        BLOCK_MATH,
        BLOCK_PARAGRAPH,
    ]
    assert cross_page[0].text == "跨页公式前："
    assert "x = 1" in cross_page[1].text and "y = x + 1" in cross_page[1].text
    assert cross_page[2].text == "跨页公式后。"
    assert [(b.page_start, b.page_end) for b in cross_page] == [
        (1, 1),
        (1, 2),
        (2, 2),
    ]
