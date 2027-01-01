# ROADMAP.md — mousehole 演进路线

**文档版本：** v1.0.0（正式版发布：安全并发硬化、整项目便携导出与内置 Skill 升级）
**状态：** v1.0.0 已落地（Alembic head `w3x4y5z6a7b8`）；完成全栈安全与并发硬化（文件预览沙盒防 XSS→RCE、Markdown 外链图片拦截与 Nginx CSP、SSRF `is_global` + DNS Pinning、队列原子租约更新与部分唯一索引、SSE 中止与异步竞态治理、KaTeX 按需加载与 `reka-ui` Modal 迁移、Docker 非 root `setpriv` 降权与健康检查）、修复 RAG 与临时/未索引附件混用静默丢弃、实装整项目 `.zip` 便携导出（反数据锁定）、升级 7 个高星开源范式内置 Skill，并补齐纯云/混合/本地配置指南与历史 Token 软预算裁剪
**定位：** 只写「接下来做什么」与「已交付阶段的一句话结果」。完整阶段规格见 `docs/archive/phase-N/`，决策理由见 `docs/adr/`，每版变更见 `docs/CHANGELOG.md`。

---

## 1. 北极星

mousehole 是面向个人的轻量 **Local-first 资料查询与文档交付工作台**（见 [ADR-0022](adr/0022-personal-workspace-focus-and-single-track-chat.md)）：围绕“资料快查 → 流式工作模式对话 → 可溯源版本化成果 → 便携导出（DOCX / Markdown / 整项目 `.zip`）”打磨核心体验，保留零依赖标准 MCP Client 接入受控外部工具。

明确边界（非目标）：不做自主修改本地代码库的 Coding Agent，不做 Dify/Coze 式的重型可视化拖拽编排平台，也不再建设面向第三方二次开发的重型场景包 Manifest / 插件式渲染注册表框架。

任何阶段都不破坏的三条底线：

1. **成果独立可追溯**：Artifact 不依附聊天，版本不覆盖历史。
2. **上下文显式受预算约束**：可用上下文 ≠ 实际输入。
3. **工具受控**：无论内置工具还是通过标准 MCP Client 接入的外部工具，统一纳入 allowlist 白名单执行；无 Shell、无任意文件系统、无未经人工确认的外部写。

新功能只回答四个问题：是否强化“资料 → 任务 → 对话 → 成果 → 复用”的闭环？是否让结果更可核对、可复现？是否通过清晰的扩展缝（标准 MCP Client / 轻量 Skill）扩展能力而非把垂直业务逻辑硬编码进内核？是否仍符合单用户、local-first、桌面优先？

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
| `v0.7.0` | Phase 9 | 内核体验与信任闭环 | Artifact 画布化（编辑追加版本、局部改写、LCS Diff）、引用原句置顶与表格/切片直达、小文档全量切片引用、URL 网页导入、PDF 表格/CSV 转 Markdown、纯扫描页无字兜底、全局默认模型与工作台视口锁死 | `6d7dd0b` | 已完成 |
| `v0.8.0` | Phase 10 | 外部连接能力（MCP Client） | 零依赖标准 MCP（2025-03-26）Client（Streamable HTTP / `stdio`）、侧边栏「工具库（`/tools`）」、逐工具三级信任策略、统一动态 `ToolRegistry`、对话内嵌人工审批卡片与输入框外部工具开关 | `3f9f229` | 已完成 |
| `v0.8.1` | Phase 10 补丁 | 稳定基线、CI 与 MCP 安全止血 | 测试全局 `DATA_DIR/STORAGE_DIR` 隔离与 `.test-artifacts` 自动清理、移除 `get_settings()` 建目录副作用、MCP `stdio` env 白名单 / 并发排空 `stderr` / Streamable HTTP 真流式 SSE / 审批跨线程安全修复、工具非法 JSON 显式报错、依赖与日志卫生收敛、GitHub Actions CI（含 PG 62 用例）与 `pyproject.toml` | `9993852` | 已完成 |
| `v0.8.2` | Phase 10 补丁 | 异步并发治理与 RAG 算法/性能提速 | Chat/Execution RAG 与 `read_task_file` 移出事件循环、模型 `httpx.AsyncClient` 连接池复用、`rag/query.py` 剥离硬编码改为通用对比拆分、RRF 共识透传至 `reranker` 与比例 QA 提权、`math.sumprod` + 词法预编译（10k 切片 P95 `233.57ms`，3.9× 提速）与基准脚本 | `e3ebfba` | 已完成 |
| `v0.9.0` | Phase 10 后续 | 单循环流式 Agent 与前端闭环 | 统一 `model/adapters.py` 流式 `tool_call_delta` 契约与厂商能力判定下沉、`chat_turn.py` 单循环流式重构（函数 `< 80` 行、预算收口、副作用审计不可擦除）、前端安全外链 / 交错 `streamBlocks` / 审批 `beforeunload` 防护、16 项挂载组件测试基线（零 DB 迁移） | `b7b43c9` | 已完成 |
| `v0.9.1` | Phase 10 后续补丁 | OCR 稳健性、连接池与 RAG 评测基线 | 默认 `qwen3-vl:4b-instruct` 非思考模型与思考耗尽诊断、`OCR_ENABLED` 开关、`?reparse=true` 与前端重解析单主按钮、`EmbeddingClient` 进程级连接池复用、通用双层 RAG 评测脚本与 40 题跨文档压测验证（零 DB 迁移） | `d985b34` | 已完成 |
| `v0.9.2` | 定位收口与架构减法 | 单轨化至 Chat、交付闭环、轻量化热配置与全局快查 | ADR-0022 取代 ADR-0017/0002；移除 Execution 与 Scheduler（迁移 `v2w3x4y5z6a7`）；`artifacts.citations` + 消息转存 + 零新增依赖 DOCX / `@media print` PDF；自定义 OpenAI 兼容 Provider + Embedding（Ollama/OpenAI 双协议）/ OCR 热配置 + 一键诊断 + `backup.sh`/`restore.sh`；Library/Ctrl+K 全局内容快查 + PDF 跨页 `heading_path` + 多跳配额；拆解 3 个巨型 SFC + 根级 `VERSION` 校验 + Playwright Mock E2E 入 CI | `93a500a` | 已完成 |
| `v0.9.3` | 前端工程硬化 | OpenAPI 契约、Atelier 原语、渲染内核与全栈 E2E | `export_openapi.py` + `openapi-typescript` + `contract.check.ts` 入 CI；`reka-ui` 无头原语（`UiSelect/UiTooltip/UiPopover/UiSkeleton`）并替换全站原生 `<select>`；`markdown-it` + KaTeX + 按需 `highlight.js` + 任务清单/脚注/含括号 URL + DOCX 兼容；定向拆解 `SettingsView`/`FilePreviewModal`/`TaskView`/`LibraryView`；真实后端联调全栈 Playwright E2E 入 CI（零 DB 迁移） | `c390934` | 已完成 |
| `v1.0.0` | 正式版收口 | 安全并发硬化、整项目便携导出、内置 Skill 升级与正式发版 | 全栈 P0/P1 安全与并发硬化（`/files/raw` 沙盒头、Markdown 禁外链图与 Nginx CSP、SSRF IP Pinning、队列原子租约 + 部分唯一索引迁移 `w3x4y5z6a7b8`、SSE 中止与异步竞态治理、KaTeX 按需加载、结构化 67 DTO 契约校验、Docker `setpriv` 非 root 降权）；修复 RAG 与临时/未索引附件混用静默丢弃及历史 Token 软预算裁剪；整项目 `.zip` 便携导出（原文件 + 对话 + 成果全版本 + 引用索引）；7 个高质量内置 Skill；无模型跳转设置与纯云/混合/本地配置指南 | 待打 `v1.0.0` tag | 已完成 |
| `v1.1.0` | 后续候选 | 原生多模型适配器与体验精进 | 轻量原生 Anthropic / Gemini 流式适配器（零新 SDK + 离线夹具） | — | 候选 |

> v0.5.1（Phase 7 补丁）、v0.6.1（Phase 8 补丁）、v0.8.1 / v0.8.2（Phase 10 补丁）与 v0.9.1（Phase 10 后续补丁）分别沿用对应阶段主题；补丁明细见 [CHANGELOG](CHANGELOG.md)。

---

## 3. 已交付阶段

| 阶段 | 版本 | 一句话结果 | 完整规格 |
|---|---|---|---|
| Phase 1–4 | v0.2.0-mvp | 核心闭环跑通：W/P/T/File、Provider 与流式、Execution/状态机/快照/Artifact/Skill/受控工具/SSE、Home/Library/Docker/E2E | [archive/phase-1-4](archive/phase-1-4/README.md) |
| Phase 5 | v0.3.0 | 复用与效率：Artifact → Library、上下文清空/分界、流程沉淀 Skill、工程硬化 | [archive/phase-5](archive/phase-5/README.md) |
| Phase 6 | v0.4.0 | 长文档与 RAG：PDF OCR、Citation、RAG 全链路、15 条评测 | [archive/phase-6](archive/phase-6/README.md) |
| Phase 7 | v0.5.0 | 知识库与数据治理：Word/Excel、Markdown 结构分块、可恢复队列、切片 HITL | [archive/phase-7](archive/phase-7/README.md) |
| Phase 8 | v0.6.0 | 正式版 UI（Atelier UI 2.0）：双主题、双动效语域、三栏工作台、命令面板、成果馆、PDF 解析构成可视化 | [archive/phase-8](archive/phase-8/README.md) |
| Phase 9 | v0.7.0 | 内核体验与信任闭环：Artifact 画布与 Diff、引用原句置顶与表格/切片直达、小文档全量切片引用、URL 网页导入与 Markdown 中间层补全 | [archive/phase-9](archive/phase-9/README.md) |
| Phase 10 | v0.8.0 | 外部连接能力：零依赖标准 MCP Client（HTTP / `stdio`）、侧边栏工具库与信任策略治理、统一 ToolRegistry 与人工审批卡片 | [archive/phase-10](archive/phase-10/README.md) |

> v0.5.1（Phase 7 补丁）、v0.6.1（Phase 8 补丁）与 v0.8.1 / v0.8.2（Phase 10 补丁）明细见 [CHANGELOG](CHANGELOG.md)。

---

## 4. 后续阶段规划与候选

> 明确非目标：不演进为自主编写/修改本地代码的 Coding Agent，也不建设可视化拖拽 DAG 工作流编排器。

- **原生多模型适配器（候选）**：基于现有 `httpx` 增加轻量原生 Anthropic / Gemini 流式适配器（统一输出既有流式事件契约，零新 SDK，配齐离线夹具测试）。
- **向量规模红线**：坚持 PostgreSQL JSON 向量 + `math.sumprod`；单库切片超过 **20,000 条** 或检索端到端 **P95 > 800ms** 时再评估引入 `pgvector`。

候选阶段不承诺固定排期；正式开工前按阶段补充“问题 / 手段 / 结果”三节与对应 ADR。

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
