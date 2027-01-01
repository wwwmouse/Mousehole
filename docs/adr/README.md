# 架构决策记录（ADR）

> 本目录记录**已经做出的、难逆的**架构决策。ADR 是**历史记录**，不是现状文档；现状看 [ARCHITECTURE](../ARCHITECTURE.md) / [DATA_MODEL](../DATA_MODEL.md)。

## 约定（长期有效）

1. **一条决策一个文件**，编号单调递增，不重排、不复用。
2. **正文写定不改**：背景 / 决策 / 后果只记录当时的事实与取舍；只允许改状态、链接、错别字。
3. **决策变化时新写一篇**：旧篇状态改为 `Superseded by ADR-XXXX` 或 `Amended by ADR-XXXX`，保留原文。
4. **补充说明用追加**：在文末加「修订记录（YYYY-MM-DD）」，不修改原文。
5. **状态只用**：Proposed / Accepted / Superseded / Amended / Deprecated。
6. **日期是决策日期**；状态变更日期写进修订记录，不覆盖决策日期。
7. **不写实现细节、不写会议记录、不复制现状文档**；需要时链接到 ARCHITECTURE / DATA_MODEL / 代码。

> ADR 会随着决策变化而“过时”，这是设计如此：它回答“当时为什么”，不回答“现在是什么”。靠 Superseded / Amended 链保留历史，而不是修改旧文。

## 索引

| 编号 | 决策 | 阶段 | 决策日期 | 状态 |
|---|---|---|---|---|
| [0001](0001-stack-and-layering.md) | 技术栈与分层（Vue 3 / FastAPI / PostgreSQL / SSE） | Phase 1–4 | 2026-11-22 | 已接受 |
| [0002](0002-in-process-scheduler.md) | 单进程调度器，不引入消息队列 | Phase 3 | 2026-11-22 | 已被 ADR-0022 取代 |
| [0003](0003-content-addressed-files.md) | 文件内容寻址与继承/引用分离 | Phase 1 | 2026-11-22 | 已接受 |
| [0004](0004-artifact-versioning.md) | Artifact 独立版本化，不写入 Conversation | Phase 1–5 | 2026-11-22 | 已接受 |
| [0005](0005-context-budget.md) | 上下文预算：可用上下文 ≠ 实际输入 | Phase 1 | 2026-11-22 | 已由 ADR-0018 修订 |
| [0006](0006-rag-text-and-ocr.md) | RAG 文本来源：页级文本 + 扫描页 OCR | Phase 6 | 2026-11-29 | 已由 ADR-0016 修订 |
| [0007](0007-rag-chunking.md) | RAG 分块：Markdown 结构优先 + 原子保护 | Phase 6–7 | 2026-12-01 | 已由 ADR-0016 修订 |
| [0008](0008-rag-index-and-vectors.md) | RAG 索引：bge-m3 + PostgreSQL JSON，不引入 pgvector | Phase 6 | 2026-11-29 | 已接受 |
| [0009](0009-rag-retrieval.md) | RAG 召回与重排：多查询 + top-k + 邻页扩展 | Phase 6 | 2026-11-29 | 已由 ADR-0014、ADR-0018 修订 |
| [0010](0010-rag-evaluation.md) | RAG 评测：15 条固定集与召回指标 | Phase 6 | 2026-11-29 | 已接受 |
| [0011](0011-knowledge-queue.md) | 知识库队列：SKIP LOCKED + worker 心跳 | Phase 7 | 2026-12-01 | 已接受 |
| [0012](0012-sse-streaming.md) | 聊天流式用 SSE，不用 WebSocket | Phase 2 | 2026-11-22 | 已接受 |
| [0013](0013-transitional-ui.md) | 过渡期 UI 不维护设计文档 | Phase 7 后续 | 2026-12-10 | 已被 ADR-0015 取代 |
| [0014](0014-rag-lexical-channel.md) | RAG 混合召回：独立词法通道（精确 token + 中文 bigram） | Phase 7（v0.5.1） | 2026-12-13 | 已接受 |
| [0015](0015-atelier-ui-system.md) | 正式版 UI 设计系统（Atelier 双主题 · 双动效语域 · 自托管字体） | Phase 8（v0.6.0） | 2026-12-14 | 已接受 |
| [0016](0016-document-parsing-and-markdown-boundary.md) | 文档解析边界：Markdown 中间层收敛与 PDF 纯扫描页无字兜底 | Phase 9（v0.7.0） | 2026-12-17 | 已接受 |
| [0017](0017-opinionated-core-and-thin-extension-seams.md) | 架构定位：强主张内核 + 薄扩展缝 | Phase 9（v0.7.0） | 2026-12-17 | 已被 ADR-0022 取代 |
| [0018](0018-decoupled-citation-and-full-chunks.md) | 上下文装配与引用溯源解耦（小文档全量切片引用） | Phase 9（v0.7.0） | 2026-12-17 | 已接受 |
| [0019](0019-static-url-import-and-ssrf-boundary.md) | 网页资料接入：显式静态抓取入库与 SSRF 安全边界 | Phase 9（v0.7.0） | 2026-12-17 | 已接受 |
| [0020](0020-mcp-client-and-tool-approval.md) | 外部连接能力：标准 MCP Client 与工具人工审批边界 | Phase 10（v0.8.0） | 2026-12-19 | 已接受 |
| [0021](0021-single-loop-streaming-agent.md) | 单循环流式 Agent 重构与前端高风险闭环补齐 | Phase 10 后续（v0.9.0） | 2026-12-20 | 已接受 |
| [0022](0022-personal-workspace-focus-and-single-track-chat.md) | 定位收口为个人轻量工作台并全面单轨化至 Chat | v0.9.2 | 2026-12-22 | 已接受 |

## 怎么读

- 想知道**为什么**选这个方案：读对应 ADR 的「背景 / 决策 / 后果」。
- 想知道**现在**是什么样：读 [ARCHITECTURE](../ARCHITECTURE.md) / [DATA_MODEL](../DATA_MODEL.md)。
- 想知道**某版本**改了什么：读 [CHANGELOG](../CHANGELOG.md)。
- 想知道**某阶段**做了什么：读 [archive/phase-N](../archive/)。
- 看到 `Superseded` / `Amended`：顺着链接读新 ADR；旧 ADR 只作历史。

## 什么时候写 / 不写

- **写**：技术栈、存储、协议、队列、分块/召回、权限模型等难逆或跨模块的决策。
- **不写**：一次性实现细节、可轻易回滚的配置、会议纪要、教程。

## 模板

```md
# ADR-XXXX: 一句话决策

- **状态：** Proposed / Accepted / Superseded by ADR-XXXX
- **日期：** YYYY-MM-DD
- **阶段：** Phase N / 主题
- **相关：** ADR-XXXX、文件/函数、外部资料

## 背景
当时的问题、约束、可选方案。

## 决策
选了什么，关键参数与边界。

## 后果
得到什么、失去什么、什么时候需要重新评估。

## 参考
代码位置、数据模型、外部资料。
```
