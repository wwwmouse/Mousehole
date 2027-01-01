# ADR-0010: RAG 评测：15 条固定集与召回指标

- **状态：** 已接受（Accepted）
- **日期：** 2026-11-29
- **阶段：** Phase 6
- **相关：** docs/archive/phase-6/README.md、scripts/eval_rag.py

## 背景

没有评测就无法判断分块、召回、重排是否变好；“单次演示手感”不可作为完成标准。

## 决策

- **固定问题集**：15 条问题，同一份 94 页培养方案、同一 bge-m3。
- **指标**：Recall@20（top-20 是否命中 expected_pages）、context recall（重排/邻页扩展后的最终 [S#] 上下文是否命中）、MRR 与 context MRR。
- **脚本**：scripts/eval_rag.py，输出 JSON；问题集在 backend/tests/fixtures/rag_eval_peiyang.json。
- **基线（2026-12-10 复测）**：Recall@20 13/15（86.7%）、context 14/15（93.3%）、MRR 0.3527、context MRR 0.3933。
- **已知缺口**：Q15（跨页课程表）未命中；不是测试问题，是分块/召回质量问题，需要单独优化。
- **待办**：评测集从 15 条扩到 20–30 条全集；迁移/E2E 复验已完成（PG 62 + E2E 3）。
- 规则：评测先于调参；分块粒度、召回数量、重排策略都以固定评测集为准。

## 后果

- 15 条样本小，单题波动会显著影响百分比；新增问题需保持同一文档与模型。
- 改分块/重排/模型必须复测并记录 MRR，不能只报 Recall。
- Q15 是当前最大的已知质量缺口；在扩集前应先决定是否投入修复。

## 参考

- docs/archive/phase-6/README.md §4.3 里程碑与验收
- scripts/eval_rag.py

## 修订记录（2027-01-01）

- **v0.8.2–v1.0.0**：`scripts/eval_rag.py` 升级为「检索层 + 生成层」双层评测框架，并在 40 题跨文档综合压测集上完成端到端回归验证。
