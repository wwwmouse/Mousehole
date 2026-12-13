# 架构决策记录（ADR）

> 一条决策一个文件，写定后不改；被新决策取代时标注 "Superseded by ADR-XXXX"。
> 阶段规格见 [docs/archive/phase-N](../archive/)；版本变更见 [CHANGELOG](../CHANGELOG.md)。

| 编号 | 决策 | 阶段 | 日期 | 状态 |
|---|---|---|---|---|
| [0001](0001-stack-and-layering.md) | 技术栈与分层（Vue 3 / FastAPI / PostgreSQL / SSE） | Phase 1–4 | 2026-11-22 | 已接受 |
| [0002](0002-in-process-scheduler.md) | 单进程调度器，不引入消息队列 | Phase 3 | 2026-11-22 | 已接受 |
| [0003](0003-content-addressed-files.md) | 文件内容寻址与继承/引用分离 | Phase 1 | 2026-11-22 | 已接受 |
| [0004](0004-artifact-versioning.md) | Artifact 独立版本化，不写入 Conversation | Phase 1–5 | 2026-11-22 | 已接受 |
| [0005](0005-context-budget.md) | 上下文预算：可用上下文 ≠ 实际输入 | Phase 1 | 2026-11-22 | 已接受 |
| [0006](0006-rag-text-and-ocr.md) | RAG 文本来源：页级文本 + 扫描页 OCR | Phase 6 | 2026-11-29 | 已接受 |
| [0007](0007-rag-chunking.md) | RAG 分块：Markdown 结构优先 + 原子保护 | Phase 6–7 | 2026-12-01 | 已接受 |
| [0008](0008-rag-index-and-vectors.md) | RAG 索引：bge-m3 + PostgreSQL JSON，不引入 pgvector | Phase 6 | 2026-11-29 | 已接受 |
| [0009](0009-rag-retrieval.md) | RAG 召回与重排：多查询 + top-k + 邻页扩展 | Phase 6 | 2026-11-29 | 已接受 |
| [0010](0010-rag-evaluation.md) | RAG 评测：15 条固定集与召回指标 | Phase 6 | 2026-11-29 | 已接受 |
| [0011](0011-knowledge-queue.md) | 知识库队列：SKIP LOCKED + worker 心跳 | Phase 7 | 2026-12-01 | 已接受 |
| [0012](0012-sse-streaming.md) | 聊天流式用 SSE，不用 WebSocket | Phase 2 | 2026-11-22 | 已接受 |
| [0013](0013-transitional-ui.md) | 过渡期 UI 不维护设计文档 | Phase 7 后续 | 2026-12-10 | 已接受 |
| [0014](0014-rag-lexical-channel.md) | RAG 混合召回：独立词法通道（精确 token + 中文 bigram） | Phase 7（v0.5.1） | 2026-12-13 | 已接受 |

> 编号按记录顺序；0001–0012 为 Phase 1–7 回填（日期取阶段交付日），0013–0014 为实时记录。按主题读用下方 RAG 专题。

**RAG 专题**：0006（文本与 OCR）→ 0007（分块）→ 0008（索引与向量）→ 0009（召回与重排）→ 0010（评测）→ 0014（词法通道）；知识库队列见 0011。按这个顺序读，就是 RAG 链路从输入到评测的完整技术栈。

## 怎么读

- **想知道为什么选这个技术**：读对应 ADR 的「背景 / 决策 / 后果」。
- **想知道某阶段做了什么**：读 [docs/archive/phase-N](../archive/)。
- **想知道某版本改了什么**：读 [CHANGELOG](../CHANGELOG.md)。
- **想知道现在是什么样**：读 [ARCHITECTURE](../ARCHITECTURE.md) / [DATA_MODEL](../DATA_MODEL.md)。

## 什么时候写 ADR

- 技术栈、存储、协议、队列、分块/召回策略等**难逆或影响多模块**的决策。
- 一次决策一个文件；不写会议记录，不写实现细节。
- 被取代时保留原文，改状态并链接新 ADR。
