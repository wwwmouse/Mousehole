# ADR-0009: RAG 召回与重排：多查询 + top-k + 邻页扩展

- **状态：** 已接受（Accepted）
- **日期：** 2026-11-29
- **阶段：** Phase 6
- **相关：** docs/archive/phase-6/README.md、ADR-0005/0010、ADR-0014（词法通道）

## 背景

单路关键词召回覆盖不了语义问题；单路向量召回又难解释。需要一条可核对、可评测的完整链路，而不是单点检索。

## 决策

- **多查询**：build_retrieval_queries 生成多个检索查询，retrieve_many 合并召回。
- **召回数量**：top-k 20（评测基线）。
- **RRF 常数**：k 默认 60（Cormack et al. 2009），通过 `RAG_RRF_K` 可调；调大更依赖多榜单共识，调小更偏向头部。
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
