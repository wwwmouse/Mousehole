"""Unit tests for the reusable dual-layer RAG evaluation helpers in scripts/eval_rag.py."""

from __future__ import annotations

import importlib.util
from pathlib import Path

_SCRIPT_PATH = Path(__file__).resolve().parents[2] / "scripts" / "eval_rag.py"
_SPEC = importlib.util.spec_from_file_location("eval_rag", _SCRIPT_PATH)
assert _SPEC is not None and _SPEC.loader is not None
eval_rag = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(eval_rag)


def test_refusal_and_keyword_coverage_helpers() -> None:
    assert eval_rag.is_refusal_answer("抱歉，资料中未提及食堂早餐关闭时间。") is True
    assert eval_rag.is_refusal_answer("无法从现有片段确定票价信息。") is True
    assert eval_rag.is_refusal_answer("图书馆凭校园卡刷卡入馆 [S1]。") is False
    assert eval_rag.is_refusal_answer("") is False

    assert eval_rag.keyword_coverage("黄色预警为 5 分以上 10 分以下", ["黄色预警", "5", "10", "退学"]) == 0.75
    assert eval_rag.keyword_coverage("任意文本", []) is None


def test_compute_summary_stratifies_categories_and_excludes_unanswerable_from_recall() -> None:
    details = [
        {
            "id": "Q1",
            "category": "fact",
            "answerable": True,
            "expected_pages": [1, 2],
            "hit": True,
            "first_relevant_rank": 1,
            "context_hit": True,
            "context_first_relevant_rank": 1,
            "all_expected_pages_hit": True,
            "embed_latency_ms": 12.0,
            "retrieval_latency_ms": 20.0,
            "generation": {
                "citation_status": "grounded",
                "citations": [{"source_id": "S1"}],
                "invalid_source_ids": [],
                "keyword_coverage": 1.0,
                "refused": False,
            },
        },
        {
            "id": "Q2",
            "category": "table",
            "answerable": True,
            "expected_pages": [3, 4],
            "hit": True,
            "first_relevant_rank": 8,
            "context_hit": False,
            "context_first_relevant_rank": None,
            "all_expected_pages_hit": False,
            "embed_latency_ms": 28.0,
            "retrieval_latency_ms": 40.0,
            "generation": {
                "citation_status": "partial",
                "citations": [{"source_id": "S2"}],
                "invalid_source_ids": ["S9"],
                "keyword_coverage": 0.5,
                "refused": False,
            },
        },
        {
            "id": "Q3",
            "category": "unanswerable",
            "answerable": False,
            "expected_pages": [],
            "hit": None,
            "first_relevant_rank": None,
            "context_hit": None,
            "context_first_relevant_rank": None,
            "all_expected_pages_hit": None,
            "embed_latency_ms": 15.0,
            "retrieval_latency_ms": 30.0,
            "generation": {
                "citation_status": "not_applicable",
                "citations": [],
                "invalid_source_ids": [],
                "keyword_coverage": None,
                "refused": True,
            },
        },
    ]

    summary = eval_rag.compute_summary(details, top_k=20)
    assert summary["total_questions"] == 3
    assert summary["answerable_questions"] == 2
    assert summary["unanswerable_questions"] == 1
    assert summary["recall@5"] == 0.5
    assert summary["recall@10"] == 1.0
    assert summary["recall@20"] == 1.0
    assert summary["context_recall"] == 0.5
    assert summary["multihop_questions"] == 2
    assert summary["multihop_full_context_recall"] == 0.5
    assert summary["embed_latency_ms_p50"] == 15.0
    assert summary["embed_latency_ms_p95"] == 28.0
    assert summary["mrr"] == round((1.0 + 1.0 / 8.0) / 2.0, 4)
    assert summary["citation_grounded_rate"] == 0.5
    assert summary["citation_valid_rate"] == round(2 / 3, 4)
    assert summary["invalid_source_rate"] == 0.5
    assert summary["avg_keyword_coverage"] == 0.75
    assert summary["refusal_accuracy"] == 1.0
    assert summary["unanswerable_zero_citation_rate"] == 1.0
    assert summary["by_category"]["fact"]["recall@5"] == 1.0
    assert summary["by_category"]["table"]["recall@5"] == 0.0
    assert summary["by_category"]["unanswerable"]["refusal_accuracy"] == 1.0


def test_compare_reports_and_markdown_rendering() -> None:
    prev = {
        "summary": {"recall@10": 0.5, "context_recall": 0.5, "mrr": 0.4},
        "questions": [
            {"id": "Q1", "answerable": True, "question": "一", "context_hit": True},
            {"id": "Q2", "answerable": True, "question": "二", "context_hit": False},
        ],
    }
    curr = {
        "meta": {"generated_at": "2026-12-20T00:00:00Z", "questions_path": "eval.json"},
        "summary": {
            "total_questions": 2,
            "answerable_questions": 2,
            "unanswerable_questions": 0,
            "recall@10": 1.0,
            "context_recall": 0.5,
            "mrr": 0.6,
            "by_category": {
                "fact": {"count": 2, "recall@5": 0.5, "recall@10": 1.0, "context_recall": 0.5, "mrr": 0.6}
            },
        },
        "questions": [
            {"id": "Q1", "category": "fact", "answerable": True, "question": "一", "context_hit": False, "expected_pages": [1], "context_pages": [2]},
            {"id": "Q2", "category": "fact", "answerable": True, "question": "二", "context_hit": True, "expected_pages": [3], "context_pages": [3]},
        ],
    }

    diff = eval_rag.compare_reports(prev, curr)
    assert diff["deltas"]["recall@10"]["delta"] == 0.5
    assert diff["deltas"]["mrr"]["delta"] == 0.2
    assert any(item.startswith("Q2:") for item in diff["improved"])
    assert any(item.startswith("Q1:") for item in diff["regressed"])

    md = eval_rag.render_markdown_report(curr, diff=diff)
    assert "# RAG 双层评测报告" in md
    assert "## 与上一版对比（Diff）" in md
    assert "## 分题型统计" in md
    assert "## 检索未命中" in md


def test_parser_max_tokens_default_and_override() -> None:
    parser = eval_rag._build_parser()
    assert parser.parse_args(["--questions", "q.json"]).max_tokens == 4096
    assert (
        parser.parse_args(["--questions", "q.json", "--max-tokens", "2048"]).max_tokens
        == 2048
    )
