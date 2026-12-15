# ROADMAP.md — mousehole 演进路线

**文档版本：** v0.6.1（Phase 8：正式版 UI 补丁收口）
**状态：** v0.6.1（Phase 8 补丁版）已交付；在 v0.6.0 正式版 UI 基础上完成 PDF 索引/OCR 并发与租约修复、单一「开始索引」入口编排、Home 极简开工台及全站文案排版收口；15 条固定评测 Recall@20 86.7%、context recall 93.3%（v0.5.1 基线）
**定位：** 只写「接下来做什么」与「已交付阶段的一句话结果」。完整阶段规格见 `docs/archive/phase-N/`，决策理由见 `docs/adr/`，每版变更见 `docs/CHANGELOG.md`。

---

## 1. 北极星

mousehole 是面向个人用户的 **Local-first AI Workspace**：让资料、任务、执行和成果在同一个工作空间里持续积累，**越用越值钱**。

任何阶段都不破坏的三条底线：

1. **成果独立可追溯**：Artifact 不依附聊天，版本不覆盖历史。
2. **上下文显式受预算约束**：可用上下文 ≠ 实际输入。
3. **工具受控**：只允许 allowlist 内工具，无 Shell、无任意文件系统、无未经确认的外部写。

新功能只回答三个问题：是否强化“资料 → 任务 → 执行 → 成果 → 复用”的闭环？是否让结果更可核对、可复现？是否仍符合单用户、local-first、桌面优先？

---

## 2. 阶段与版本总览

> **发版约定（v1.0.0 前）**：版本以本表为准，不强行在 GitHub 打 tag，避免 tag 堆积；每行记录该版本的参考提交，便于回溯。v1.0.0 起再正式打 tag。

| 版本 | 阶段 | 主题 | 主要交付 | 参考提交 | 状态 |
|---|---|---|---|---|---|
| `v0.1.0-mvp` | MVP 早期 | 基础闭环雏形 | MVP 早期可用快照（Phase 1–4 完成基线之前） | `de08b8d` | 历史快照 |
| `v0.2.0-mvp` | Phase 1–4 | MVP：核心闭环与可用性 | Workspace / Project / Task / File 与文件继承；Provider 适配与流式；Execution Pipeline、状态机、快照、Artifact 版本、Skill、受控工具、SSE；Home 统计、Project Overview、Library 筛选、Docker、备份恢复、E2E | `9bfb8ba` | 已完成 |
| `v0.3.0`（tag `v0.3.0-mvp`） | Phase 5 | 复用与效率 | Artifact → Library；聊天上下文清空/恢复与分界线；流程沉淀元 Skill；历史条数配置化；工程硬化（线程池 / 脱敏 / Postgres 迁移测试） | `ba4fdcf` | 已完成 |
| `v0.4.0` | Phase 6 | 长文档与 RAG | PDF 页级 OCR；Citation（编号 / 校验 / 跳转）；RAG 完整链路（分片 / 索引 / 召回 / 重排 / 生成）；15 条评测基线 | `9792096` | 已完成（MVP 基线） |
| `v0.5.0` | Phase 7 | 知识库与数据治理 | 首发：Word/Excel 接入；Markdown 统一表示与结构分块；可恢复队列与页级进度；切片 HITL；QA 补丁与重索引保留人工结果 | `50415ac` | 已完成 |
| `v0.5.1` | Phase 7 | 知识库与数据治理 | 补丁：向量 + 词法混合召回（RRF）、RRF k 可配、ChatPanel/FilePreviewModal 拆分、Docker 上传上限对齐 | `3b5cd56` | 已完成 |
| `v0.6.0` | Phase 8 | 正式版 UI（Atelier UI 2.0） | Alabaster Studio / Obsidian Slate 双主题、双动效语域、自托管字体与 `lucide-vue-next` 图标、UI 原语库、命令面板（`Ctrl+K`）、后台任务中心、三栏工作台、全局成果馆（`GET /api/v1/artifacts`）、PDF 解析构成可视化与 Markdown 增强 | `b17e4bc` | 已完成 |
| `v0.6.1` | Phase 8 补丁 | 索引并发稳定性与 UI 收口 | 索引与页面准备合并单一入口、Worker 租约保护与心跳保活、Home 极简开工台与全宽 7 日统计、成果馆 4 列排版与全站文案一致性修正 | `4a38187` | 已完成 |
| `v0.7.0` | Phase 9 | 集成与自动化（候选） | Office 导出、只读 MCP、GitHub/仓库分析、IDE/CLI 导出、外部 Agent 接入 | — | 未排期 |
| `v0.8.0` | Phase 10 | 能力体系（候选） | Skill 版本/组合、轻量 Workflow 模板、Mini Eval、成本报表、`save_skill` 自动化 | — | 未排期 |

> v0.5.1（Phase 7 补丁）与 v0.6.1（Phase 8 补丁）分别沿用对应阶段主题；补丁明细见 [CHANGELOG](CHANGELOG.md)。

---

## 3. 已交付阶段

| 阶段 | 版本 | 一句话结果 | 完整规格 |
|---|---|---|---|
| Phase 1–4 | v0.2.0-mvp | 核心闭环跑通：W/P/T/File、Provider 与流式、Execution/状态机/快照/Artifact/Skill/受控工具/SSE、Home/Library/Docker/E2E | [archive/phase-1-4](archive/phase-1-4/README.md) |
| Phase 5 | v0.3.0 | 复用与效率：Artifact → Library、上下文清空/分界、流程沉淀 Skill、工程硬化 | [archive/phase-5](archive/phase-5/README.md) |
| Phase 6 | v0.4.0 | 长文档与 RAG：PDF OCR、Citation、RAG 全链路、15 条评测 | [archive/phase-6](archive/phase-6/README.md) |
| Phase 7 | v0.5.0 | 知识库与数据治理：Word/Excel、Markdown 结构分块、可恢复队列、切片 HITL | [archive/phase-7](archive/phase-7/README.md) |
| Phase 8 | v0.6.0 | 正式版 UI（Atelier UI 2.0）：双主题、双动效语域、三栏工作台、命令面板、成果馆、PDF 解析构成可视化 | [archive/phase-8](archive/phase-8/README.md) |

> v0.5.1（Phase 7 补丁）与 v0.6.1（Phase 8 补丁）明细见 [CHANGELOG](CHANGELOG.md#061---2026-12-15)。

---

## 4. 后续阶段候选

- **Phase 9 集成与自动化（v0.7.0）**：Office 导出、只读 MCP、GitHub/仓库分析、IDE/CLI 导出、外部 Agent 接入（先有权限与审批模型）。
- **Phase 10 能力体系（v0.8.0）**：Skill 版本/组合、轻量 Workflow 模板、Mini Eval、成本报表、`save_skill` 自动化。
- **Phase 7 后续增强**：重排模型、query rewrite、DOCX/PDF 导出、pgvector 评估、OCR 文本基线复核。

均不承诺时间；触发条件满足后按阶段重新写“问题 / 手段 / 结果”三节。

---

## 5. 文档地图与维护约定

| 文档 | 回答什么 | 何时更新 |
|---|---|---|
| `docs/ROADMAP.md` | 阶段总览、版本表、下一阶段 | 阶段开始/结束 |
| `docs/adr/` | 一条决策一个文件（技术栈 / 架构 / RAG） | 做出难逆决策时 |
| `docs/CHANGELOG.md` | 每个版本的用户可见变更 | 发布时 |
| `docs/ARCHITECTURE.md` | 当前架构（只写现状） | 结构变化时 |
| `docs/DATA_MODEL.md` | 当前数据模型（只写现状） | 表/规则变化时 |
| `docs/archive/phase-N/` | 已交付阶段的完整规格（冻结） | 阶段交付后搬入 |

**阶段流程**

1. **开始**：在 ROADMAP 写「问题 / 手段 / 结果」三节；难逆决策写一条 ADR。
2. **交付**：更新 CHANGELOG、ARCHITECTURE / DATA_MODEL 与测试结果。
3. **收尾**：把阶段规格搬入 `docs/archive/phase-N/`，ROADMAP 只留摘要与链接。

**约定**

- ARCHITECTURE / DATA_MODEL 只描述现状，不复述历史；历史看归档与 ADR。
- ADR 写定后不改，被新决策取代时标注 `Superseded by ADR-XXXX`。
- 版本以 ROADMAP 的版本表为准；v1.0.0 前不打 Git tag。
