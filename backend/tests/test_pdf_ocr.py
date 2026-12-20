"""PDF 路由与 OCR 编排测试（不依赖真实 VLM）。"""

from __future__ import annotations

import json

import httpx
import pymupdf
import pytest

from app.modules.document.ocr_service import process_pdf
from app.modules.document.pdf_router import ROUTE_OCR, ROUTE_TEXT, inspect_pdf
from app.modules.document.vlm_ocr import VlmOcrClient, VlmOcrConfig
from app.shared.exceptions import FileParseError, UnprocessableError


def _png_bytes() -> bytes:
    pixmap = pymupdf.Pixmap(
        pymupdf.csRGB, pymupdf.IRect(0, 0, 8, 8), False
    )
    pixmap.clear_with(255)
    return pixmap.tobytes("png")


PNG_1PX = _png_bytes()


def _text_pdf(text: str = "Hello OCR") -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=320, height=240)
    page.insert_text((40, 80), text, fontsize=16)
    data = doc.tobytes()
    doc.close()
    return data


def _image_pdf(pages: int = 1) -> bytes:
    doc = pymupdf.open()
    for _ in range(pages):
        page = doc.new_page(width=320, height=240)
        page.insert_image(page.rect, stream=PNG_1PX)
    data = doc.tobytes()
    doc.close()
    return data


def _mixed_pdf() -> bytes:
    doc = pymupdf.open()
    text_page = doc.new_page(width=320, height=240)
    text_page.insert_text((40, 80), "native page", fontsize=16)
    image_page = doc.new_page(width=320, height=240)
    image_page.insert_image(image_page.rect, stream=PNG_1PX)
    data = doc.tobytes()
    doc.close()
    return data


class _FakeVlm:
    def __init__(self) -> None:
        self.pages: list[int] = []

    def recognize_page(self, image_png: bytes, page_no: int) -> str:
        assert image_png.startswith(b"\x89PNG")
        self.pages.append(page_no)
        return f"OCR 第 {page_no} 页"


def test_render_scale_caps_pixels_below_limit():
    from app.modules.ocr.service import _render_scale

    # A4 点尺寸；200dpi 会超过 1.5MP，必须等比缩小。
    scale = _render_scale(595.0, 842.0, 200, 1_500_000)
    pixels = (595.0 * scale) * (842.0 * scale)

    assert pixels <= 1_500_000
    assert pixels > 1_400_000

    small = _render_scale(595.0, 842.0, 100, 1_500_000)
    assert abs(small - 100 / 72.0) < 1e-9


def test_inspect_routes_text_pdf_to_text_layer() -> None:
    inspection = inspect_pdf(_text_pdf())
    assert inspection.page_count == 1
    assert inspection.route == ROUTE_TEXT
    assert inspection.text_chars > 0


def test_inspect_routes_image_pdf_to_ocr() -> None:
    inspection = inspect_pdf(_image_pdf())
    assert inspection.route == ROUTE_OCR
    assert inspection.pages[0].route == ROUTE_OCR
    assert inspection.image_coverage >= 70


def test_mixed_pdf_routes_pages_independently() -> None:
    inspection = inspect_pdf(_mixed_pdf())
    assert inspection.route == "mixed"
    assert inspection.pages[0].route == ROUTE_TEXT
    assert inspection.pages[1].route == ROUTE_OCR


def test_mixed_pdf_merges_native_and_vlm_pages_in_order() -> None:
    fake = _FakeVlm()
    result = process_pdf(
        _mixed_pdf(),
        filename="mixed.pdf",
        dpi=72,
        client=fake,  # type: ignore[arg-type]
    )
    assert result.route == "mixed"
    assert [page.source for page in result.pages] == ["native", "vlm"]
    assert "native page" in result.pages[0].text
    assert "OCR 第 2 页" in result.pages[1].text
    assert fake.pages == [2]


def test_text_route_extracts_native_text() -> None:
    result = process_pdf(_text_pdf("native text"), filename="text.pdf")
    assert result.route == ROUTE_TEXT
    assert result.pages[0].source == "native"
    assert "native text" in result.pages[0].text


def test_ocr_route_renders_and_calls_vlm() -> None:
    fake = _FakeVlm()
    result = process_pdf(
        _image_pdf(pages=2),
        filename="scan.pdf",
        dpi=72,
        limit=2,
        client=fake,  # type: ignore[arg-type]
    )
    assert result.route == ROUTE_OCR
    assert result.processed_pages == 2
    assert [page.source for page in result.pages] == ["vlm", "vlm"]
    assert fake.pages == [1, 2]
    assert "OCR 第 1 页" in result.pages[0].text


def test_ocr_route_requires_client() -> None:
    with pytest.raises(UnprocessableError, match="扫描页"):
        process_pdf(_image_pdf(), filename="scan.pdf")


def test_invalid_pdf_raises_parse_error() -> None:
    with pytest.raises(FileParseError):
        inspect_pdf(b"definitely not a pdf")


def test_vlm_client_openai_payload_and_content_parsing() -> None:
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["json"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "choices": [
                    {"message": {"content": "```markdown\n第一页文字\n```"}}
                ]
            },
        )

    config = VlmOcrConfig(
        base_url="http://localhost:11434/v1",
        model="qwen3-vl:4b",
        api_key="ollama",
    )
    client = VlmOcrClient(
        config, transport=httpx.MockTransport(handler)
    )
    try:
        text = client.recognize_page(PNG_1PX, 1)
    finally:
        client.close()

    assert text == "第一页文字"
    assert captured["url"] == "http://localhost:11434/v1/chat/completions"
    content = captured["json"]["messages"][0]["content"]
    assert content[1]["image_url"]["url"].startswith("data:image/png;base64,")
    assert captured["json"]["model"] == "qwen3-vl:4b"


def test_half_page_scan_and_sparse_text_scan_fallback_to_ocr() -> None:
    doc = pymupdf.open()
    # 第 1 页：无文字，仅占 ~36% 面积的图片（低于 70% 阈值，必须触发无字兜底走 OCR）
    p1 = doc.new_page(width=400, height=400)
    p1.insert_image(pymupdf.Rect(40, 40, 280, 280), stream=PNG_1PX)
    # 第 2 页：仅页码 + 占 ~36% 面积的图片（< 30 字），也应走 OCR
    p2 = doc.new_page(width=400, height=400)
    p2.insert_text((180, 380), "- 2 -", fontsize=10)
    p2.insert_image(pymupdf.Rect(40, 40, 280, 280), stream=PNG_1PX)
    # 第 3 页：少量文字 + 小 Logo（< 15% 图片面积），保持走 text
    p3 = doc.new_page(width=400, height=400)
    p3.insert_text((40, 60), "Cover", fontsize=14)
    p3.insert_image(pymupdf.Rect(10, 10, 70, 70), stream=PNG_1PX)
    # 第 4 页：纯空白页（0% 图片），保持走 text
    doc.new_page(width=400, height=400)
    data = doc.tobytes()
    doc.close()

    inspection = inspect_pdf(data)
    assert inspection.pages[0].route == ROUTE_OCR
    assert inspection.pages[1].route == ROUTE_OCR
    assert inspection.pages[2].route == ROUTE_TEXT
    assert inspection.pages[3].route == ROUTE_TEXT
    assert inspection.route == "mixed"


def test_native_pdf_vector_table_converts_to_markdown_without_duplication() -> None:
    from app.modules.document.pdf_markdown import extract_page_markdown

    doc = pymupdf.open()
    page = doc.new_page(width=500, height=400)
    page.insert_text((40, 40), "Intro paragraph before table", fontsize=12)

    # 绘制 3x2 网格线表格
    x_cols = [40, 180, 320]
    y_rows = [70, 100, 130, 160]
    for y in y_rows:
        page.draw_line((x_cols[0], y), (x_cols[-1], y))
    for x in x_cols:
        page.draw_line((x, y_rows[0]), (x, y_rows[-1]))
    cells = [
        ("Dept", "Budget"),
        ("Cloud", "480"),
        ("Security", "110"),
    ]
    for r_idx, row in enumerate(cells):
        for c_idx, val in enumerate(row):
            page.insert_text((x_cols[c_idx] + 8, y_rows[r_idx] + 20), val, fontsize=11)

    page.insert_text((40, 210), "Outro paragraph after table", fontsize=12)
    data = doc.tobytes()
    doc.close()

    with pymupdf.open(stream=data, filetype="pdf") as parsed_doc:
        md = extract_page_markdown(parsed_doc[0])

    assert "| Dept | Budget |" in md
    assert "| Cloud | 480 |" in md
    assert "| Security | 110 |" in md
    assert "Intro paragraph before table" in md
    assert "Outro paragraph after table" in md
    assert md.index("Intro paragraph before table") < md.index("| Dept | Budget |")
    assert md.index("| Security | 110 |") < md.index("Outro paragraph after table")
    # 表格正文不应被当作纯文本再重复输出一次
    assert md.count("Cloud") == 1

    result = process_pdf(data, filename="vec_table.pdf")
    assert result.route == ROUTE_TEXT
    assert "| Cloud | 480 |" in result.pages[0].text


def test_vlm_client_reports_thinking_exhaustion_explicitly() -> None:
    from app.shared.exceptions import ProviderError

    def thinking_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "finish_reason": "length",
                        "message": {
                            "content": "",
                            "reasoning": "<think>long reasoning</think>",
                        },
                    }
                ]
            },
        )

    def empty_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"content": ""},
                    }
                ]
            },
        )

    client_think = VlmOcrClient(
        VlmOcrConfig(base_url="http://localhost:11434/v1", model="qwen3-vl:4b"),
        transport=httpx.MockTransport(thinking_handler),
    )
    try:
        with pytest.raises(ProviderError, match="思考阶段耗尽输出上限") as exc_info:
            client_think.recognize_page(PNG_1PX, 4)
        assert "qwen3-vl:4b-instruct" in exc_info.value.message
        assert exc_info.value.details["finish_reason"] == "length"
        assert exc_info.value.details["reasoning_chars"] > 0
    finally:
        client_think.close()

    client_empty = VlmOcrClient(
        VlmOcrConfig(base_url="http://localhost:11434/v1", model="qwen3-vl:4b-instruct"),
        transport=httpx.MockTransport(empty_handler),
    )
    try:
        with pytest.raises(ProviderError, match="VLM 未返回文字"):
            client_empty.recognize_page(PNG_1PX, 226)
    finally:
        client_empty.close()
