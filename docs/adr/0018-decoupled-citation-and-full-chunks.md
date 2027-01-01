# ADR-0018: 上下文装配与引用溯源解耦（小文档全量切片引用）

- **状态：** 已接受（Accepted）
- **日期：** 2026-12-17
- **阶段：** Phase 9（v0.7.0 · 内核体验与信任闭环）
- **相关：** [ADR-0005](0005-context-budget.md)（局部修订）、[ADR-0009](0009-rag-retrieval.md)（局部修订）、[ARCHITECTURE.md §5.2.1](../ARCHITECTURE.md)

## 背景

[ADR-0005](0005-context-budget.md) 与 [ADR-0009](0009-rag-retrieval.md) 将文档分为“长文档（切片数 ≥ `rag_min_chunks` 走 RAG `[S#]`）”与“小文档（直接走全文注入）”。但在旧实现中，“全文注入”只为已制备页文本的 PDF 扫描 `--- 第 N 页 ---` 页码标记；对于 `.md`、`.docx`、`.xlsx`、`.csv` 等常见短文档（例如仅 10 个切片的 `ROADMAP.md`），即便已经完成了知识库索引，对话上下文中也没有任何 `[S#]` 锚点与引用指令，`citations` 恒为空列表，导致**“切片较少反而不出任何引用”**。

此外，旧版引用点击弹窗仅展示切片原文，缺少与“AI 回答原句”的直接对照，跨分页切片在切换至切片治理时也仅高光而不自动跳页滚动。

## 决策

1. **正交解耦「召回范围」与「引用锚点」**
   - 当任务关联资料总切片数 `< rag_min_chunks`（默认 20），但**全部可用文件均已建立切片索引**时，不再退回裸全文，而是改走 **`full_chunks` 路径**（`build_full_chunks_context`）：按最近更新顺序与原文档 `chunk_index` 升序全量注入切片，并逐片分配 `[S1]..[Sk]` 编号与完整 `citations` 元数据（含 `chunk_id` 与 `heading_path`），同时受 `budget_tokens` 约束。
   - **防御混合态静默丢资料**：仅当全部可用文件均已索引时启用 `full_chunks`；若任务同时包含已索引文件与未索引文件，整体回退 `full_text` 原文拼接，宁可降级为全文也绝不悄悄漏掉未索引资料。

2. **前后端一致的双向核验契约**
   - 新增单切片位置查询接口 `GET /api/v1/files/{file_id}/chunks/{chunk_id}` 返回 0-based `position`，使前端无需全量拉取即可精确跳转至跨分页目标切片。
   - 前端点击行内 `[S#]` / `[filename p.N]` 或底部来源芯片时，提取对应的 AI 回答原句固定展示于文件预览切换栏上方；「文件内容」容器内部高亮并居中滚动至命中段落或表格行；切换「切片治理」则自动按 `position` 切页并居中滚动至目标切片。

## 后果

- **得到**：短文档在保留 **100% 全文无损（零 Top-K 漏召回）** 的同时，首次获得了与长文档完全一致的 `[S#]` 行内引用、来源校验与点击直达原文/切片体验；上下文来源 `context_kind` 清晰区分为 `rag` / `full_chunks` / `full_text`。
- **失去 / 代价**：小文档必须至少索引一次后才能享受 `[S#]` 全量切片引用（完全未索引文件仍按原有全文路径与 PDF 页码兼容逻辑运行）。
- **重评估时机**：未来若引入文档结构级全量节点树（无须预先 embedding 即可生成 `[S#]` 锚点），或调整 `rag_min_chunks` 阈值及跨文件混合拼装策略时，再评估是否把未索引文件也纳入按需即时分段锚点。

## 参考

- [`backend/app/modules/rag/context.py`](../../backend/app/modules/rag/context.py)
- [`backend/app/modules/rag/service.py`](../../backend/app/modules/rag/service.py)
- [`backend/app/modules/conversation/chat_context.py`](../../backend/app/modules/conversation/chat_context.py)
- [`frontend/src/utils/citation.ts`](../../frontend/src/utils/citation.ts)
- [`frontend/src/utils/documentLocator.ts`](../../frontend/src/utils/documentLocator.ts)

## 修订记录（2027-01-01）

- **v1.0.0**：支持 RAG 与未索引附件混合态装配——当已索引切片满足 `rag_min_chunks` 走 RAG 路径且同时存在未索引的临时/Skill/项目附件时，未索引附件在剩余预算内顺延 `[S#]` 编号追加注入，不再静默丢弃；未达 `rag_min_chunks` 且含未索引文件时仍回退 `full_text`。
