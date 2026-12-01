"""Markdown 结构块解析测试。"""

from __future__ import annotations

from app.modules.rag.markdown_blocks import (
    BLOCK_CODE,
    BLOCK_HEADING,
    BLOCK_LIST,
    BLOCK_MATH,
    BLOCK_PARAGRAPH,
    BLOCK_TABLE,
    BLOCK_TABLE_PAGE,
    looks_like_table_page,
    parse_markdown_pages,
)

FENCE = chr(96) * 3


def test_heading_path_and_page_span_across_pages() -> None:
    blocks = parse_markdown_pages(
        [
            (1, "# 学生手册\n\n## 第一章 总则\n\n第一条 内容。"),
            (2, "第二条 内容。"),
        ]
    )

    types = [block.type for block in blocks]
    assert types.count(BLOCK_HEADING) == 2
    assert types.count(BLOCK_PARAGRAPH) == 2
    paragraph = [block for block in blocks if block.type == BLOCK_PARAGRAPH]
    assert paragraph[0].heading_path == "学生手册 > 第一章 总则"
    assert paragraph[0].page_start == 1
    assert paragraph[1].page_start == 2
    assert paragraph[1].heading_path == "学生手册 > 第一章 总则"


def test_code_fence_is_atomic_and_not_parsed_as_markdown() -> None:
    text = f"{FENCE}python\n# 这是注释\n\nprint(1)\n{FENCE}"
    blocks = parse_markdown_pages([(1, f"说明\n\n{text}")])

    code = [block for block in blocks if block.type == BLOCK_CODE]
    assert len(code) == 1
    assert code[0].atomic is True
    assert "# 这是注释" in code[0].text
    assert "print(1)" in code[0].text
    # 代码块里的 # 不能被解析成标题。
    assert all(block.type != BLOCK_HEADING for block in blocks)


def test_table_is_one_atomic_block() -> None:
    table = "| 课程 | 学分 |\n| --- | --- |\n| 高等数学 | 4 |\n| 大学英语 | 3 |"
    blocks = parse_markdown_pages([(1, f"表前说明\n\n{table}\n\n表后说明")])

    tables = [block for block in blocks if block.type == BLOCK_TABLE]
    assert len(tables) == 1
    assert tables[0].atomic is True
    assert "| 高等数学 | 4 |" in tables[0].text
    assert len([block for block in blocks if block.type == BLOCK_PARAGRAPH]) == 2


def test_math_block_is_atomic() -> None:
    blocks = parse_markdown_pages([(1, "$$\na^2 + b^2 = c^2\n$$")])

    math = [block for block in blocks if block.type == BLOCK_MATH]
    assert len(math) == 1
    assert math[0].atomic is True
    assert "a^2 + b^2 = c^2" in math[0].text


def test_list_items_are_grouped_into_one_block() -> None:
    blocks = parse_markdown_pages([(1, "- 第一项\n- 第二项\n- 第三项")])

    lists = [block for block in blocks if block.type == BLOCK_LIST]
    assert len(lists) == 1
    assert lists[0].text.count("- ") == 3


def test_pdf_table_page_detector_marks_whole_page_atomic() -> None:
    page = "\n".join(
        f"JS1000{i:02d} 课程{i} 3 48 3 1 必修" for i in range(1, 12)
    )
    assert looks_like_table_page(page) is True

    blocks = parse_markdown_pages(
        [(1, page)], table_page_detector=looks_like_table_page
    )
    assert len(blocks) == 1
    assert blocks[0].type == BLOCK_TABLE_PAGE
    assert blocks[0].atomic is True
    assert "JS100001" in blocks[0].text


def test_blank_pages_are_skipped() -> None:
    blocks = parse_markdown_pages([(1, "   "), (2, "有效内容")])
    assert len(blocks) == 1
    assert blocks[0].page_start == 2


def test_code_fence_keeps_page_span_across_pages() -> None:
    first = f"{FENCE}\nline-1"
    second = f"line-2\n{FENCE}"
    blocks = parse_markdown_pages([(1, first), (2, second)])

    code = [block for block in blocks if block.type == BLOCK_CODE]
    assert len(code) == 1
    assert (code[0].page_start, code[0].page_end) == (1, 2)
