#!/usr/bin/env python
"""RAG 评测脚本：读取固定问题集，运行召回并输出 Recall/MRR。

问题集格式（JSON 数组）：
[
  {
    "question": "……",
    "expected_file": "3.计算机学院2024版本科培养方案.pdf",
    "expected_pages": [22, 23],
    "expected_answer": "……"
  }
]

示例：
    python scripts/eval_rag.py --questions eval.json --file-id <uuid>
    python scripts/eval_rag.py --questions eval.json --top-k 10 --output eval_result.json
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_ROOT = REPO_ROOT / "backend"
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

# 从仓库根目录运行时，.env 里的 ../storage 相对路径会指向错误位置；
# 显式提供仓库绝对路径，避免 Settings 初始化时创建目录失败。
os.environ.setdefault("STORAGE_DIR", str(REPO_ROOT / "storage"))
os.environ.setdefault("DATA_DIR", str(REPO_ROOT / "data"))

import uuid  # noqa: E402

from app.infrastructure.database.session import get_session_factory
from app.modules.file.models import File
from app.modules.rag.embeddings import EmbeddingClient
from app.modules.rag.retriever import retrieve


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="RAG 召回评测")
    parser.add_argument(
        "--questions", type=Path, required=True, help="评测问题 JSON"
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("rag_eval_result.json"),
        help="结果输出 JSON",
    )
    parser.add_argument(
        "--file-id",
        action="append",
        default=[],
        help="只评测指定文件；可重复，不填则使用全部已索引文件",
    )
    parser.add_argument("--top-k", type=int, default=10)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    questions = json.loads(
        args.questions.read_text(encoding="utf-8-sig")
    )
    if not isinstance(questions, list):
        print("问题集必须是 JSON 数组", file=sys.stderr)
        return 2

    with get_session_factory()() as session:
        from sqlalchemy import distinct, select

        if args.file_id:
            file_ids = [uuid.UUID(value) for value in args.file_id]
        else:
            from app.modules.rag.models import FileChunk

            file_ids = list(
                session.scalars(select(distinct(FileChunk.file_id)))
            )
        names = {
            str(row.id): row.filename
            for row in session.scalars(select(File).where(File.id.in_(file_ids)))
        } if file_ids else {}
        client = EmbeddingClient()
        details = []
        hits = 0
        rr_sum = 0.0
        try:
            for item in questions:
                query = str(item.get("question", "")).strip()
                expected_pages = set(
                    int(page)
                    for page in item.get("expected_pages", [])
                )
                expected_file = str(item.get("expected_file") or "")
                if not query:
                    continue
                candidates = retrieve(
                    session,
                    file_ids,
                    query,
                    client=client,
                    top_k=args.top_k,
                )
                relevant_rank = None
                for rank, candidate in enumerate(candidates, start=1):
                    page_matches = (
                        not expected_pages
                        or candidate.chunk.page_start in expected_pages
                        or candidate.chunk.page_end in expected_pages
                    )
                    file_matches = (
                        not expected_file
                        or names.get(str(candidate.chunk.file_id))
                        == expected_file
                    )
                    if page_matches and file_matches:
                        relevant_rank = rank
                        break
                hit = relevant_rank is not None
                hits += int(hit)
                if relevant_rank:
                    rr_sum += 1.0 / relevant_rank
                details.append(
                    {
                        "question": query,
                        "expected_file": expected_file,
                        "expected_pages": sorted(expected_pages),
                        "hit": hit,
                        "first_relevant_rank": relevant_rank,
                        "results": [
                            {
                                "file_id": str(candidate.chunk.file_id),
                                "filename": names.get(
                                    str(candidate.chunk.file_id), ""
                                ),
                                "page_no": candidate.chunk.page_start,
                                "vector_score": round(
                                    candidate.vector_score, 4
                                ),
                                "keyword_score": round(
                                    candidate.keyword_score, 4
                                ),
                                "preview": candidate.chunk.text[:120],
                            }
                            for candidate in candidates
                        ],
                    }
                )
        finally:
            client.close()

    total = len(details)
    summary = {
        "total_questions": total,
        "hit_count": hits,
        f"recall@{args.top_k}": round(hits / total, 4) if total else 0.0,
        "mrr": round(rr_sum / total, 4) if total else 0.0,
    }
    payload = {"summary": summary, "questions": details}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False), file=sys.stderr)
    print(f"结果写入 {args.output}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
