#!/usr/bin/env python
"""PDF 分片 CLI：PyMuPDF 提取页文本，LangChain 递归切块并保留页码。

示例：
    python scripts/chunk_pdf.py "E:\\school\\3.计算机学院2024版本科培养方案.pdf"
    python scripts/chunk_pdf.py "...pdf" --chunk-size 900 --chunk-overlap 120 --output chunks.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_ROOT = REPO_ROOT / "backend"
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

import pymupdf  # noqa: E402

from app.modules.rag.chunker import (  # noqa: E402
    DEFAULT_CHUNK_OVERLAP,
    DEFAULT_CHUNK_SIZE,
    split_pages,
)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="PDF 页文本 → LangChain 分片（保留 page_no）"
    )
    parser.add_argument("input", type=Path, help="输入 PDF")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("chunks.json"),
        help="输出 JSON，默认 ./chunks.json",
    )
    parser.add_argument(
        "--chunk-size",
        type=int,
        default=DEFAULT_CHUNK_SIZE,
        help=f"每块最大字符数，默认 {DEFAULT_CHUNK_SIZE}",
    )
    parser.add_argument(
        "--chunk-overlap",
        type=int,
        default=DEFAULT_CHUNK_OVERLAP,
        help=f"块间重叠字符数，默认 {DEFAULT_CHUNK_OVERLAP}",
    )
    parser.add_argument(
        "--max-pages",
        type=int,
        default=None,
        help="只处理前 N 页（用于抽样）",
    )
    return parser


def _extract_pages(path: Path, max_pages: int | None) -> tuple[list[tuple[int, str]], int]:
    doc = pymupdf.open(path)
    try:
        if doc.needs_pass:
            raise ValueError("PDF 已加密，无法读取")
        page_count = doc.page_count
        limit = page_count if max_pages is None else min(page_count, max_pages)
        pages: list[tuple[int, str]] = []
        for index in range(limit):
            page = doc[index]
            pages.append((index + 1, page.get_text("text") or ""))
        return pages, page_count
    finally:
        doc.close()


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    path: Path = args.input
    if not path.is_file():
        print(f"输入文件不存在：{path}", file=sys.stderr)
        return 2
    if args.chunk_overlap >= args.chunk_size:
        print("chunk-overlap 必须小于 chunk-size", file=sys.stderr)
        return 2

    try:
        pages, page_count = _extract_pages(path, args.max_pages)
        chunks = split_pages(
            pages,
            chunk_size=args.chunk_size,
            chunk_overlap=args.chunk_overlap,
        )
    except Exception as exc:  # noqa: BLE001 - CLI 必须显式报告失败
        print(f"分片失败：{exc.__class__.__name__}: {exc}", file=sys.stderr)
        return 1

    payload = {
        "source": str(path),
        "page_count": page_count,
        "processed_pages": len(pages),
        "chunk_size": args.chunk_size,
        "chunk_overlap": args.chunk_overlap,
        "total_chunks": len(chunks),
        "chunks": [chunk.to_dict() for chunk in chunks],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(
        f"完成：{len(pages)}/{page_count} 页，{len(chunks)} 个块 → {args.output}",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
