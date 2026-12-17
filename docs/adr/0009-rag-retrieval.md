# ADR-0009: RAG 召回与重排：多查询 + top-k + 邻页扩展

- **状态：** 已修订（Amended by [ADR-0018](0018-decoupled-citation-and-full-chunks.md)）
- **日期：** 2026-11-29
- **阶段：** Phase 6
- **相关：** docs/archive/phase-6/README.md、ADR-0005/0010、ADR-0014（词法通道）

## 背景

单路关键词召回覆盖不了语义问题；单路向量召回又难解释。需要一条可核对、可评测的完整链路，而不是单点检索。

## 决策

- **多查询**：build_retrieval_queries 生成多个检索查询，retrieve_many 合并召回。
- **召回数量**：top-k 20（评测基线）。
- **邻页扩展**：对命中页做邻页扩展，改善跨页/上下文不足。
- **重排**：对召回结果做相关性重排；独立重排模型训练不在本阶段。
- **人工补丁加权**：QA 补丁作为独立切片参与召回，小幅加权，上下文标记“人工补丁”。
- **引用**：进入模型的片段编号 [S1]…，携带 file_id/page_no/chunk_id；服务端校验，非法引用剔除；无来源明确说明。
- 小文档仍可走全文，但 Citation 与检索路径共用。

## 后果

- 多查询增加 embedding 调用与延迟；top-k 20 增加上下文压力，需要预算裁剪。
- 邻页扩展提升连续性，但可能引入无关页；评测需区分 Recall 与 context recall。
- 重排/扩页策略变更会改变引用编号，必须整体重建上下文。
- 任何召回策略变更都要重跑固定评测（ADR-0010）。

## 参考

- docs/archive/phase-6/README.md §4.2 提问侧
- ARCHITECTURE.md rag/query.py、rag/retriever.py、rag/context.py

## 修订记录（2026-12-17）

- **局部修订（由 [ADR-0018](0018-decoupled-citation-and-full-chunks.md) 修订）**：对“已索引但总切片数未达 `rag_min_chunks` 的小文档”新增 `full_chunks` 全量 `[S#]` 切片上下文路径（不走 Top-K 召回，按原文顺序全量注入），使小文档同样完整复用 `[S#]` 引用校验与前端溯源闭环。召回、重排与邻页扩展主链路决策不变。
