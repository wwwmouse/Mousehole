#!/usr/bin/env python
"""通用 RAG 双层评测脚本：支持分层检索指标、可选生成层指标、报告 Diff 与 Markdown 导出。

检索层（零 LLM 成本）：
- recall@5 / recall@10 / recall@20 / recall@<top_k>
- context_recall：重排与邻页扩展后的最终 [S#] 上下文命中率
- mrr / context_mrr：首个相关结果排名倒数均值
- by_category：按题型分层统计
- retrieval_latency_ms_p50 / p95：单题检索+上下文装配耗时

生成层（需传 --with-generation）：
- citation_grounded_rate：可回答题中 citation_status == grounded 的占比
- citation_valid_rate：所有输出引用中合法引用的比例
- invalid_source_rate：出现不存在 [S#] 引用的题目比例
- avg_keyword_coverage：可回答题答案要点的关键词命中率均值
- refusal_accuracy：无答案题（answerable=false）正确拒答的比例
- unanswerable_zero_citation_rate：无答案题不乱挂引用的比例

示例：
    python scripts/eval_rag.py --questions data/eval/set.json --file-id <uuid> \
        --with-generation --output data/eval/reports/v091.json --markdown data/eval/reports/v091.md
    python scripts/eval_rag.py --questions data/eval/set.json --compare prev.json --output curr.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_ROOT = REPO_ROOT / "backend"
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

os.environ.setdefault("STORAGE_DIR", str(REPO_ROOT / "storage"))
os.environ.setdefault("DATA_DIR", str(REPO_ROOT / "data"))

REFUSAL_PHRASES = (
    "未提及",
    "未找到",
    "没有说明",
    "未包含",
    "无法确定",
    "不在资料中",
    "未提供",
    "没有相关",
    "无法从",
    "没有提到",
    "资料中无",
    "并未提及",
    "没有涉及",
    "未记载",
    "not mentioned",
    "cannot determine",
)

_REFUSAL_SYSTEM_ADDENDUM = (
    "如果资料片段中没有依据可以回答问题，请明确说明「资料中未提及」，不要编造事实或引用。"
)


def is_refusal_answer(text: str) -> bool:
    """Detect whether a model answer explicitly refuses due to missing evidence."""
    normalized = (text or "").casefold()
    if not normalized.strip():
        return False
    return any(phrase.casefold() in normalized for phrase in REFUSAL_PHRASES)


def keyword_coverage(text: str, keywords: list[str]) -> float | None:
    """Return case-insensitive substring hit ratio across expected keywords."""
    cleaned = [str(kw).strip() for kw in keywords if str(kw).strip()]
    if not cleaned:
        return None
    haystack = (text or "").casefold()
    hits = sum(1 for kw in cleaned if kw.casefold() in haystack)
    return round(hits / len(cleaned), 4)


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, math.ceil(len(ordered) * pct / 100.0) - 1))
    return round(ordered[index], 2)


def _hit_at_k(details: list[dict[str, Any]], k: int) -> float:
    if not details:
        return 0.0
    hits = sum(
        1
        for item in details
        if item.get("first_relevant_rank") is not None
        and int(item["first_relevant_rank"]) <= k
    )
    return round(hits / len(details), 4)


def _safe_avg(values: list[float]) -> float:
    if not values:
        return 0.0
    return round(sum(values) / len(values), 4)


def _compute_generation_summary(
    answerable: list[dict[str, Any]],
    unanswerable: list[dict[str, Any]],
) -> dict[str, Any]:
    gen_ans = [item for item in answerable if item.get("generation")]
    gen_unans = [item for item in unanswerable if item.get("generation")]
    if not gen_ans and not gen_unans:
        return {}
    out: dict[str, Any] = {}
    if gen_ans:
        grounded = sum(
            1
            for item in gen_ans
            if item["generation"].get("citation_status") == "grounded"
        )
        out["citation_grounded_rate"] = round(grounded / len(gen_ans), 4)
        invalid_q = sum(
            1
            for item in gen_ans
            if item["generation"].get("invalid_source_ids")
        )
        out["invalid_source_rate"] = round(invalid_q / len(gen_ans), 4)
        total_cited = 0
        total_invalid = 0
        for item in gen_ans:
            gen = item["generation"]
            valid_n = len(gen.get("citations") or [])
            invalid_n = len(gen.get("invalid_source_ids") or [])
            total_cited += valid_n + invalid_n
            total_invalid += invalid_n
        out["citation_valid_rate"] = (
            round((total_cited - total_invalid) / total_cited, 4)
            if total_cited
            else 0.0
        )
        kw_scores = [
            float(item["generation"]["keyword_coverage"])
            for item in gen_ans
            if item["generation"].get("keyword_coverage") is not None
        ]
        if kw_scores:
            out["avg_keyword_coverage"] = _safe_avg(kw_scores)
    if gen_unans:
        refused = sum(1 for item in gen_unans if item["generation"].get("refused"))
        zero_cite = sum(
            1
            for item in gen_unans
            if not (item["generation"].get("citations") or [])
        )
        out["refusal_accuracy"] = round(refused / len(gen_unans), 4)
        out["unanswerable_zero_citation_rate"] = round(zero_cite / len(gen_unans), 4)
    return out


def compute_summary(details: list[dict[str, Any]], *, top_k: int) -> dict[str, Any]:
    """Compute overall and per-category retrieval/generation metrics."""
    answerable = [item for item in details if item.get("answerable", True) is not False]
    unanswerable = [item for item in details if item.get("answerable", True) is False]
    ans_n = len(answerable)
    retrieval_hits = sum(1 for item in answerable if item.get("hit"))
    context_hits = sum(1 for item in answerable if item.get("context_hit"))
    rr_values = [
        (1.0 / int(item["first_relevant_rank"])) if item.get("first_relevant_rank") else 0.0
        for item in answerable
    ]
    ctx_rr_values = [
        (1.0 / int(item["context_first_relevant_rank"]))
        if item.get("context_first_relevant_rank")
        else 0.0
        for item in answerable
    ]
    latencies = [
        float(item["retrieval_latency_ms"])
        for item in details
        if item.get("retrieval_latency_ms") is not None
    ]
    embed_latencies = [
        float(item["embed_latency_ms"])
        for item in details
        if item.get("embed_latency_ms") is not None
    ]
    multihop_items = [
        item
        for item in answerable
        if len(item.get("expected_pages") or []) > 1
        and item.get("all_expected_pages_hit") is not None
    ]
    summary: dict[str, Any] = {
        "total_questions": len(details),
        "answerable_questions": ans_n,
        "unanswerable_questions": len(unanswerable),
        "retrieval_hit_count": retrieval_hits,
        "context_hit_count": context_hits,
        "recall@5": _hit_at_k(answerable, 5),
        "recall@10": _hit_at_k(answerable, 10),
        "recall@20": _hit_at_k(answerable, 20),
        f"recall@{top_k}": round(retrieval_hits / ans_n, 4) if ans_n else 0.0,
        "context_recall": round(context_hits / ans_n, 4) if ans_n else 0.0,
        "mrr": _safe_avg(rr_values),
        "context_mrr": _safe_avg(ctx_rr_values),
        "retrieval_latency_ms_p50": _percentile(latencies, 50),
        "retrieval_latency_ms_p95": _percentile(latencies, 95),
    }
    if embed_latencies:
        summary["embed_latency_ms_p50"] = _percentile(embed_latencies, 50)
        summary["embed_latency_ms_p95"] = _percentile(embed_latencies, 95)
    if multihop_items:
        full_hits = sum(1 for item in multihop_items if item.get("all_expected_pages_hit"))
        summary["multihop_questions"] = len(multihop_items)
        summary["multihop_full_context_recall"] = round(full_hits / len(multihop_items), 4)
    summary.update(_compute_generation_summary(answerable, unanswerable))

    by_category: dict[str, dict[str, Any]] = {}
    categories = sorted({str(item.get("category") or "general") for item in details})
    for cat in categories:
        subset = [item for item in details if str(item.get("category") or "general") == cat]
        sub_ans = [item for item in subset if item.get("answerable", True) is not False]
        sub_unans = [item for item in subset if item.get("answerable", True) is False]
        cat_entry: dict[str, Any] = {"count": len(subset)}
        if sub_ans:
            cat_entry["recall@5"] = _hit_at_k(sub_ans, 5)
            cat_entry["recall@10"] = _hit_at_k(sub_ans, 10)
            cat_entry["context_recall"] = round(
                sum(1 for i in sub_ans if i.get("context_hit")) / len(sub_ans), 4
            )
            cat_entry["mrr"] = _safe_avg(
                [
                    (1.0 / int(i["first_relevant_rank"]))
                    if i.get("first_relevant_rank")
                    else 0.0
                    for i in sub_ans
                ]
            )
        cat_entry.update(_compute_generation_summary(sub_ans, sub_unans))
        by_category[cat] = cat_entry
    summary["by_category"] = by_category
    return summary


def compare_reports(prev: dict[str, Any], curr: dict[str, Any]) -> dict[str, Any]:
    """Compare summary metrics and per-question retrieval/refusal outcomes."""
    prev_sum = prev.get("summary") or {}
    curr_sum = curr.get("summary") or {}
    deltas: dict[str, dict[str, float]] = {}
    for key, curr_val in curr_sum.items():
        if key == "by_category" or not isinstance(curr_val, (int, float)) or isinstance(curr_val, bool):
            continue
        prev_val = prev_sum.get(key)
        if isinstance(prev_val, (int, float)) and not isinstance(prev_val, bool):
            deltas[key] = {
                "prev": round(float(prev_val), 4),
                "curr": round(float(curr_val), 4),
                "delta": round(float(curr_val) - float(prev_val), 4),
            }

    def _index_by_key(report: dict[str, Any]) -> dict[str, dict[str, Any]]:
        indexed: dict[str, dict[str, Any]] = {}
        for item in report.get("questions") or []:
            key = str(item.get("id") or item.get("question") or "")
            if key:
                indexed[key] = item
        return indexed

    prev_q = _index_by_key(prev)
    curr_q = _index_by_key(curr)
    improved: list[str] = []
    regressed: list[str] = []
    for key, c_item in curr_q.items():
        p_item = prev_q.get(key)
        if not p_item:
            continue
        label = f"{key}: {str(c_item.get('question') or '')[:40]}"
        if c_item.get("answerable", True) is False:
            p_ok = bool((p_item.get("generation") or {}).get("refused"))
            c_ok = bool((c_item.get("generation") or {}).get("refused"))
        else:
            p_ok = bool(p_item.get("context_hit"))
            c_ok = bool(c_item.get("context_hit"))
        if not p_ok and c_ok:
            improved.append(label)
        elif p_ok and not c_ok:
            regressed.append(label)
    return {"deltas": deltas, "improved": improved, "regressed": regressed}


def render_markdown_report(
    payload: dict[str, Any], diff: dict[str, Any] | None = None
) -> str:
    """Render evaluation JSON payload (and optional diff) into a Markdown report."""
    summary = payload.get("summary") or {}
    meta = payload.get("meta") or {}
    lines = [
        "# RAG 双层评测报告",
        "",
        f"- **生成时间**：{meta.get('generated_at', '')}",
        f"- **问题集**：`{meta.get('questions_path', '')}`（共 {summary.get('total_questions', 0)} 题：可回答 {summary.get('answerable_questions', 0)} / 无答案 {summary.get('unanswerable_questions', 0)}）",
    ]
    if meta.get("provider"):
        lines.append(f"- **生成模型**：`{meta.get('provider')}/{meta.get('model')}`")
    lines.extend(["", "## 总体指标", "", "| 指标 | 数值 |", "| --- | --- |"])
    ordered_keys = [
        "recall@5",
        "recall@10",
        "recall@20",
        "context_recall",
        "multihop_full_context_recall",
        "mrr",
        "context_mrr",
        "embed_latency_ms_p50",
        "embed_latency_ms_p95",
        "retrieval_latency_ms_p50",
        "retrieval_latency_ms_p95",
        "citation_grounded_rate",
        "citation_valid_rate",
        "invalid_source_rate",
        "avg_keyword_coverage",
        "refusal_accuracy",
        "unanswerable_zero_citation_rate",
    ]
    for key in ordered_keys:
        if key in summary:
            lines.append(f"| `{key}` | {summary[key]} |")

    if diff and diff.get("deltas"):
        lines.extend(["", "## 与上一版对比（Diff）", "", "| 指标 | 上版 | 本版 | 变化 |", "| --- | --- | --- | --- |"])
        for key, item in diff["deltas"].items():
            sign = "+" if item["delta"] > 0 else ""
            lines.append(f"| `{key}` | {item['prev']} | {item['curr']} | {sign}{item['delta']} |")
        if diff.get("improved"):
            lines.append("\n**改善题目**：" + "；".join(diff["improved"]))
        if diff.get("regressed"):
            lines.append("\n**回退题目**：" + "；".join(diff["regressed"]))

    by_cat = summary.get("by_category") or {}
    if by_cat:
        lines.extend(
            [
                "",
                "## 分题型统计",
                "",
                "| 题型 | 题数 | R@5 | R@10 | ctx_recall | MRR | grounded / refusal | kw_cov |",
                "| --- | --- | --- | --- | --- | --- | --- | --- |",
            ]
        )
        for cat, info in by_cat.items():
            extra = (
                f"refusal={info['refusal_accuracy']}"
                if "refusal_accuracy" in info
                else f"grounded={info['citation_grounded_rate']}"
                if "citation_grounded_rate" in info
                else "-"
            )
            kw = info.get("avg_keyword_coverage", "-")
            lines.append(
                f"| `{cat}` | {info.get('count', 0)} | {info.get('recall@5', '-')} | "
                f"{info.get('recall@10', '-')} | {info.get('context_recall', '-')} | "
                f"{info.get('mrr', '-')} | {extra} | {kw} |"
            )

    questions = payload.get("questions") or []
    misses = [
        q for q in questions if q.get("answerable", True) is not False and not q.get("context_hit")
    ]
    if misses:
        lines.extend(["", "## 检索未命中（context_hit=false）", ""])
        for item in misses:
            lines.append(
                f"- **{item.get('id', '-')}**（`{item.get('category', 'general')}`）：{item.get('question')} "
                f"| 期望页 {item.get('expected_pages')} | 召回首名={item.get('first_relevant_rank')} "
                f"| 实际 ctx 页={item.get('context_pages')[:12]}"
            )

    gen_items = [q for q in questions if q.get("generation")]
    if gen_items:
        lines.extend(
            [
                "",
                "## 生成层抽检",
                "",
                "| ID | 题型 | 期望页 | 命中/拒答 | 引用状态 | kw覆盖 | 回答摘要 |",
                "| --- | --- | --- | --- | --- | --- | --- |",
            ]
        )
        for item in gen_items:
            gen = item["generation"]
            status = (
                f"refused={gen.get('refused')}"
                if item.get("answerable", True) is False
                else f"ctx={item.get('context_hit')}"
            )
            snippet = str(gen.get("answer") or "").replace("\n", " ").replace("|", "\\|")[:100]
            lines.append(
                f"| {item.get('id', '-')} | `{item.get('category', 'general')}` | "
                f"{item.get('expected_pages')} | {status} | {gen.get('citation_status')} "
                f"(bad={len(gen.get('invalid_source_ids') or [])}) | "
                f"{gen.get('keyword_coverage', '-')} | {snippet} |"
            )
    return "\n".join(lines) + "\n"


def _page_range_matches(
    expected_pages: set[int], page_start: int, page_end: int | None
) -> bool:
    if not expected_pages:
        return True
    end = page_end if page_end is not None and page_end >= page_start else page_start
    return any(page in expected_pages for page in range(page_start, end + 1))


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="通用 RAG 双层评测")
    parser.add_argument("--questions", type=Path, required=True, help="评测问题 JSON")
    parser.add_argument(
        "--output", type=Path, default=Path("rag_eval_result.json"), help="结果输出 JSON"
    )
    parser.add_argument("--markdown", type=Path, default=None, help="可选 Markdown 报告输出路径")
    parser.add_argument("--compare", type=Path, default=None, help="可选上一版结果 JSON（计算 Diff）")
    parser.add_argument(
        "--file-id", action="append", default=[], help="只评测指定文件；可重复，不填则用全部已索引文件"
    )
    parser.add_argument("--top-k", type=int, default=20)
    parser.add_argument("--database-url", type=str, default=None, help="可选覆盖 DATABASE_URL")
    parser.add_argument(
        "--embedding-base-url", type=str, default=None, help="可选覆盖 RAG_EMBEDDING_BASE_URL"
    )
    parser.add_argument("--with-generation", action="store_true", help="同时评测生成层（调用模型）")
    parser.add_argument("--provider", type=str, default=None, help="生成层指定 provider")
    parser.add_argument("--model", type=str, default=None, help="生成层指定 model")
    parser.add_argument(
        "--max-tokens",
        type=int,
        default=4096,
        help="生成层 max_tokens 上限（默认 4096，兼容思考模型）",
    )
    return parser


def _run_generation(
    *,
    provider: str,
    model: str,
    question: str,
    context: Any,
    expected_keywords: list[str],
    max_tokens: int = 4096,
) -> dict[str, Any]:
    from app.modules.conversation.chat_prompts import RAG_CITATION_PROMPT, SYSTEM_PROMPT
    from app.modules.conversation.citations import citation_status, extract_citations
    from app.modules.model import service as model_service

    system_text = (
        SYSTEM_PROMPT
        + "\n\n"
        + RAG_CITATION_PROMPT
        + "\n\n"
        + _REFUSAL_SYSTEM_ADDENDUM
        + ("\n\n" + context.text if context is not None else "")
    )
    messages = [
        {"role": "system", "content": system_text},
        {"role": "user", "content": question},
    ]
    t0 = time.perf_counter()
    outcome = asyncio.run(
        model_service.complete_chat(
            provider,
            model,
            messages,
            temperature=0.0,
            max_tokens=max_tokens,
        )
    )
    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    answer = str(outcome.get("content") or "").strip()
    citations = extract_citations(answer, context)
    status_info = citation_status(answer, context)
    return {
        "answer": answer,
        "latency_ms": latency_ms,
        "usage": outcome.get("usage"),
        "citations": citations,
        "citation_status": status_info["status"],
        "invalid_source_ids": status_info["invalid_source_ids"],
        "refused": is_refusal_answer(answer),
        "keyword_coverage": keyword_coverage(answer, expected_keywords),
    }


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.database_url:
        os.environ["DATABASE_URL"] = args.database_url
    if args.embedding_base_url:
        os.environ["RAG_EMBEDDING_BASE_URL"] = args.embedding_base_url

    from app.core.config import clear_settings_cache, get_settings

    clear_settings_cache()
    from app.infrastructure.database.session import get_session_factory
    from app.modules.file.models import File
    from app.modules.model import service as model_service
    from app.modules.rag.context import build_chat_context
    from app.modules.rag.embeddings import EmbeddingClient
    from app.modules.rag.query import build_retrieval_queries
    from app.modules.rag.retriever import retrieve_many

    questions = json.loads(args.questions.read_text(encoding="utf-8-sig"))
    if not isinstance(questions, list):
        print("问题集必须是 JSON 数组", file=sys.stderr)
        return 2

    gen_provider: str | None = None
    gen_model: str | None = None
    if args.with_generation:
        gen_provider, gen_model, _cfg = model_service.resolve_model(
            None, None, args.provider, args.model
        )
        print(f"生成层启用：{gen_provider}/{gen_model}", file=sys.stderr)

    with get_session_factory()() as session:
        from sqlalchemy import distinct, select

        if args.file_id:
            file_ids = [uuid.UUID(value) for value in args.file_id]
        else:
            from app.modules.rag.models import FileChunk

            file_ids = list(session.scalars(select(distinct(FileChunk.file_id))))
        names = (
            {
                str(row.id): row.filename
                for row in session.scalars(select(File).where(File.id.in_(file_ids)))
            }
            if file_ids
            else {}
        )
        client = EmbeddingClient()
        orig_embed_texts = client.embed_texts
        embed_timer = {"ms": 0.0}

        def _timed_embed_texts(texts: list[str]) -> list[list[float]]:
            et0 = time.perf_counter()
            try:
                return orig_embed_texts(texts)
            finally:
                embed_timer["ms"] += (time.perf_counter() - et0) * 1000.0

        client.embed_texts = _timed_embed_texts  # type: ignore[method-assign]
        details: list[dict[str, Any]] = []
        settings = get_settings()
        try:
            for idx, item in enumerate(questions, start=1):
                query = str(item.get("question", "")).strip()
                if not query:
                    continue
                qid = str(item.get("id") or f"Q{idx:02d}")
                category = str(item.get("category") or "general")
                answerable = item.get("answerable", True) is not False
                expected_pages = {int(page) for page in item.get("expected_pages", [])}
                expected_file = str(item.get("expected_file") or "")
                expected_keywords = [
                    str(kw) for kw in (item.get("expected_keywords") or [])
                ]

                embed_timer["ms"] = 0.0
                t0 = time.perf_counter()
                candidates = retrieve_many(
                    session,
                    file_ids,
                    build_retrieval_queries(query, []),
                    client=client,
                    top_k=args.top_k,
                )

                def matches(
                    file_id: str,
                    page_start: int,
                    page_end: int | None = None,
                    *,
                    _expected_file: str = expected_file,
                    _expected_pages: set[int] = expected_pages,
                ) -> bool:
                    file_ok = not _expected_file or names.get(str(file_id)) == _expected_file
                    return file_ok and _page_range_matches(_expected_pages, page_start, page_end)

                relevant_rank = None
                if answerable:
                    for rank, candidate in enumerate(candidates, start=1):
                        if matches(
                            str(candidate.chunk.file_id),
                            candidate.chunk.page_start,
                            candidate.chunk.page_end,
                        ):
                            relevant_rank = rank
                            break

                context = build_chat_context(
                    session,
                    file_ids,
                    query,
                    client=client,
                    candidates=candidates,
                    budget_tokens=settings.rag_context_budget_tokens,
                )
                retrieval_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                context_citations = context.citations if context else []
                context_rank = None
                if answerable:
                    for rank, citation in enumerate(context_citations, start=1):
                        if matches(
                            str(citation.get("file_id", "")),
                            int(citation.get("page_no") or 0),
                        ):
                            context_rank = rank
                            break

                context_pages = [
                    int(citation.get("page_no") or 0) for citation in context_citations
                ]
                context_page_set = set(context_pages)
                all_expected_pages_hit = (
                    all(page in context_page_set for page in expected_pages)
                    if answerable and len(expected_pages) > 1
                    else None
                )
                entry: dict[str, Any] = {
                    "id": qid,
                    "category": category,
                    "answerable": answerable,
                    "question": query,
                    "expected_file": expected_file,
                    "expected_pages": sorted(expected_pages),
                    "expected_keywords": expected_keywords,
                    "hit": relevant_rank is not None if answerable else None,
                    "first_relevant_rank": relevant_rank,
                    "context_hit": context_rank is not None if answerable else None,
                    "context_first_relevant_rank": context_rank,
                    "all_expected_pages_hit": all_expected_pages_hit,
                    "embed_latency_ms": round(embed_timer["ms"], 2),
                    "retrieval_latency_ms": retrieval_ms,
                    "context_pages": context_pages,
                    "results": [
                        {
                            "file_id": str(candidate.chunk.file_id),
                            "filename": names.get(str(candidate.chunk.file_id), ""),
                            "page_no": candidate.chunk.page_start,
                            "page_end": candidate.chunk.page_end,
                            "vector_score": round(candidate.vector_score, 4),
                            "keyword_score": round(candidate.keyword_score, 4),
                            "rrf_score": round(candidate.rrf_score, 6)
                            if candidate.rrf_score is not None
                            else None,
                            "preview": candidate.chunk.text[:140],
                        }
                        for candidate in candidates
                    ],
                }
                if args.with_generation and gen_provider and gen_model:
                    entry["generation"] = _run_generation(
                        provider=gen_provider,
                        model=gen_model,
                        question=query,
                        context=context,
                        expected_keywords=expected_keywords,
                        max_tokens=args.max_tokens,
                    )
                    print(
                        f"[{idx}/{len(questions)}] {qid} ({category}) "
                        f"ctx={entry['context_hit']} status={entry['generation']['citation_status']} "
                        f"refused={entry['generation']['refused']} kw={entry['generation']['keyword_coverage']}",
                        file=sys.stderr,
                    )
                else:
                    print(
                        f"[{idx}/{len(questions)}] {qid} ({category}) "
                        f"r_rank={relevant_rank} ctx_rank={context_rank} ({retrieval_ms}ms)",
                        file=sys.stderr,
                    )
                details.append(entry)
        finally:
            client.close()
            from app.modules.rag import embeddings as rag_embeddings

            rag_embeddings.close_shared_client()
            if args.with_generation:
                asyncio.run(model_service.shutdown())

    summary = compute_summary(details, top_k=args.top_k)
    payload: dict[str, Any] = {
        "meta": {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "questions_path": str(args.questions),
            "top_k": args.top_k,
            "file_ids": [str(fid) for fid in file_ids],
            "provider": gen_provider,
            "model": gen_model,
            "max_tokens": args.max_tokens,
        },
        "summary": summary,
        "questions": details,
    }
    diff: dict[str, Any] | None = None
    if args.compare:
        prev_payload = json.loads(args.compare.read_text(encoding="utf-8-sig"))
        diff = compare_reports(prev_payload, payload)
        payload["diff"] = diff

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    if args.markdown:
        args.markdown.parent.mkdir(parents=True, exist_ok=True)
        args.markdown.write_text(
            render_markdown_report(payload, diff=diff), encoding="utf-8"
        )
        print(f"Markdown 报告写入 {args.markdown}", file=sys.stderr)

    print(json.dumps(summary, ensure_ascii=False), file=sys.stderr)
    print(f"结果写入 {args.output}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
