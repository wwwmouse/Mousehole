#!/usr/bin/env python
"""RAG 检索性能基准脚本：合成 1k / 5k / 10k × 1024 维切片，对比旧纯 Python 与当前实现。

用途：
- 量化评估单机 Python + JSON 向量在个人资料库规模下的纯评分耗时（不含 Ollama embedding 网络耗时）；
- 对比旧版 `sum(x*y for x,y in zip(...))` 与新版 `math.sumprod` + 模长预计算的提速倍数；
- 为后续是否需要引入 `numpy` 或 `pgvector`（阈值：目标规模 P95 > 300ms）提供客观数据。

示例：
    backend/.venv/Scripts/python.exe scripts/bench_rag_retrieval.py
    backend/.venv/Scripts/python.exe scripts/bench_rag_retrieval.py --sizes 1000 5000 10000 --runs 5
"""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics
import sys
import time
from pathlib import Path
from types import SimpleNamespace

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_ROOT = REPO_ROOT / "backend"
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.modules.rag.retriever import (  # noqa: E402
    RRF_K,
    _CompiledLexicalQuery,
    _cosine_with_norms,
    _vector_norm,
    keyword_score,
)


def _legacy_cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def _make_dataset(size: int, dims: int, seed: int = 42):
    rng = random.Random(seed)
    query_vec = [rng.uniform(-1.0, 1.0) for _ in range(dims)]
    # 使用少量基底向量加微小扰动快速生成逼真的 1024 维切片分布
    basis = [[rng.uniform(-1.0, 1.0) for _ in range(dims)] for _ in range(16)]
    rows = []
    for idx in range(size):
        base = basis[idx % len(basis)]
        delta = (idx % 100) * 0.001
        vec = [val + delta for val in base]
        text = (
            f"章节 {idx // 10} 段落 {idx}：系统架构与检索策略说明，编号 DOC-{idx:04d}，"
            "用于评估中文词法 bigram 与高维余弦混合召回延迟。"
        )
        rows.append((SimpleNamespace(heading_path=f"第{idx // 20}章", text=text), vec))
    return query_vec, rows


def _score_legacy(query: str, query_vec: list[float], rows) -> list[int]:
    vec_scores = [_legacy_cosine(query_vec, vec) for _, vec in rows]
    lex_scores = [
        keyword_score(query, f"{chunk.heading_path} {chunk.text}")
        for chunk, _ in rows
    ]
    rrf = [0.0] * len(rows)
    for rank, idx in enumerate(
        sorted(range(len(rows)), key=lambda i: vec_scores[i], reverse=True), start=1
    ):
        rrf[idx] += 1.0 / (RRF_K + rank)
    lex_hits = [i for i, s in enumerate(lex_scores) if s > 0.0]
    for rank, idx in enumerate(
        sorted(lex_hits, key=lambda i: lex_scores[i], reverse=True), start=1
    ):
        rrf[idx] += 1.0 / (RRF_K + rank)
    return sorted(range(len(rows)), key=lambda i: rrf[i], reverse=True)[:20]


def _score_optimized(query: str, query_vec: list[float], rows) -> list[int]:
    q_norm = _vector_norm(query_vec)
    vec_scores = [
        _cosine_with_norms(query_vec, q_norm, vec, _vector_norm(vec))
        for _, vec in rows
    ]
    compiled = _CompiledLexicalQuery.compile(query)
    lex_scores = [
        compiled.score(f"{chunk.heading_path} {chunk.text}")
        for chunk, _ in rows
    ]
    rrf = [0.0] * len(rows)
    for rank, idx in enumerate(
        sorted(range(len(rows)), key=lambda i: vec_scores[i], reverse=True), start=1
    ):
        rrf[idx] += 1.0 / (RRF_K + rank)
    lex_hits = [i for i, s in enumerate(lex_scores) if s > 0.0]
    for rank, idx in enumerate(
        sorted(lex_hits, key=lambda i: lex_scores[i], reverse=True), start=1
    ):
        rrf[idx] += 1.0 / (RRF_K + rank)
    return sorted(range(len(rows)), key=lambda i: rrf[i], reverse=True)[:20]


def _percentile(values: list[float], ratio: float) -> float:
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, math.ceil(len(ordered) * ratio) - 1))
    return ordered[idx]


def main() -> int:
    parser = argparse.ArgumentParser(description="RAG 混合检索性能基准")
    parser.add_argument(
        "--sizes",
        type=int,
        nargs="+",
        default=[1000, 5000, 10000],
        help="测试的切片规模列表",
    )
    parser.add_argument("--dims", type=int, default=1024, help="向量维度（默认 bge-m3 1024）")
    parser.add_argument("--runs", type=int, default=5, help="每个规模重复次数")
    parser.add_argument("--json", action="store_true", help="输出 JSON 格式结果")
    args = parser.parse_args()

    query = "DOC-0042 检索策略与混合召回延迟"
    report = []
    for size in args.sizes:
        query_vec, rows = _make_dataset(size, args.dims)
        legacy_ms: list[float] = []
        opt_ms: list[float] = []
        for _ in range(args.runs):
            t0 = time.perf_counter()
            top_legacy = _score_legacy(query, query_vec, rows)
            legacy_ms.append((time.perf_counter() - t0) * 1000.0)

            t1 = time.perf_counter()
            top_opt = _score_optimized(query, query_vec, rows)
            opt_ms.append((time.perf_counter() - t1) * 1000.0)

            assert top_legacy == top_opt, "优化后 Top-20 排序与旧版不一致"

        leg_p50 = round(statistics.median(legacy_ms), 2)
        leg_p95 = round(_percentile(legacy_ms, 0.95), 2)
        opt_p50 = round(statistics.median(opt_ms), 2)
        opt_p95 = round(_percentile(opt_ms, 0.95), 2)
        speedup = round(leg_p50 / opt_p50, 2) if opt_p50 > 0 else 0.0
        report.append(
            {
                "chunks": size,
                "dims": args.dims,
                "runs": args.runs,
                "legacy_p50_ms": leg_p50,
                "legacy_p95_ms": leg_p95,
                "optimized_p50_ms": opt_p50,
                "optimized_p95_ms": opt_p95,
                "speedup": speedup,
            }
        )

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(
            f"RAG 混合检索基准（dims={args.dims}, runs={args.runs}, 不含 Ollama 网络与 DB 传输）"
        )
        print(
            f"{'切片数':>8} | {'旧版 P50':>10} | {'旧版 P95':>10} | "
            f"{'新版 P50':>10} | {'新版 P95':>10} | {'提速':>6}"
        )
        print("-" * 68)
        for item in report:
            print(
                f"{item['chunks']:>8} | "
                f"{item['legacy_p50_ms']:>8.2f}ms | {item['legacy_p95_ms']:>8.2f}ms | "
                f"{item['optimized_p50_ms']:>8.2f}ms | {item['optimized_p95_ms']:>8.2f}ms | "
                f"{item['speedup']:>5.2f}x"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
