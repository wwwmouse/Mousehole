# CHANGELOG

> 本文件记录每个版本的用户可见变更。版本号以 [docs/ROADMAP.md](ROADMAP.md) 的版本表为准；v1.0.0 前不打 Git tag。
> 格式参考 Keep a Changelog；每个阶段的完整规格见 [docs/archive/phase-N/](archive/)。

## [0.6.1] - 2026-12-15

### Changed

- 页文本准备（OCR/文本层）与索引合并为单一「开始索引」入口：索引任务自动编排页面准备，移除独立的「开始 OCR / 解析页面」按钮。
- 索引进行中不再允许单独启动 OCR（API 返回 409）；OCR 任务等待/复用活动任务，不再并发创建第二个页面准备任务。
- 优化主页与全站交互细节：Home 页收口为极简开工台 + 2×2 继续工作卡片 + 全宽 7 日统计柱状图（移除底部窄栏成果与档案面板，补充顶部活动状态）；侧栏移除 `LOCAL STUDIO` 副标并支持直接导航；成果馆列表改为自适应 4 列并剥离正文重复首行标题；全部任务页模型列改为单行缩略显示。
- 统一后端 `/api/v1/health` 版本字段读取 FastAPI `app.version`（`0.6.1`），修正此前硬编码为 `0.1.0` 的问题。
- 优化部分前端弹窗与状态提示文案，消除内部术语（如移除任务页中英混杂标签、`.num` 误用于中文标签、状态文案与按钮命名统一）。
- 调高 `RAG_JOB_STALE_SECONDS` 默认值至 `300s` 并增加索引流水线心跳保活线程，防止大 PDF 单页 VLM OCR 或大批量向量生成期间误判失联。
- E2E：全部任务页与核心闭环用例对齐当前 UI（筛选控件、重复成果文本）。

### Fixed

- 同一文件并发两个 OCR 任务或老 Worker 失租重排后继续清理，导致 `file_page_unique` 冲突、删光页面与自动分片，使索引在 embed 阶段报 `chunk_embeddings` 外键错误；清理前校验 Worker 租约，活动索引任务存在时不再删除其分片。
- 修复索引任务等待或执行内置 OCR 失败后吞掉异常并重复起任务的问题，改为向上传播真实 OCR 错误并保留可重试标记；等待阶段同步响应协作式取消；修复部分失败页下 `total_pages` 与 `failed_pages` 统计口径。
- 修复 Home 极简开工台活动条不显示文件名的错误。

### Verification

- SQLite 241 passed / 前端单测 99 passed / E2E 3 passed（1 skipped: real-model）。

## [0.6.0] - 2026-12-14

> Phase 8「正式版 UI（Atelier UI 2.0）」：Alabaster Studio 浅色 + Obsidian Slate 暗色双主题 · 双动效语域 · 三栏工作台。

### Added

- 设计系统决策 [ADR-0015](adr/0015-atelier-ui-system.md)（取代 [ADR-0013](adr/0013-transitional-ui.md)）与阶段归档 [archive/phase-8](archive/phase-8/README.md)；不单独维护厚重 `DESIGN.md`，令牌以 [`frontend/src/styles/main.css`](../frontend/src/styles/main.css) 为唯一事实源。
- 基础 UI 原语库 `frontend/src/components/ui/`（`UiButton / UiBadge / UiTabs / UiField / UiEmpty / UiTable / UiSplitPane`）及单元测试 `frontend/tests/unit/ui.spec.ts`。
- 全局命令面板（`Ctrl+K` / `Cmd+K`，顶栏与三栏任务工作台直达）与顶栏后台任务中心（`ActivityCenter`）。
- 全局成果馆 `/artifacts` 及后端只读接口 `GET /api/v1/artifacts`（含 `backend/tests/test_artifacts_api.py`，不改动数据库表结构）。
- 自托管字体（`@fontsource-variable/inter`、`@fontsource/instrument-serif`、`@fontsource-variable/jetbrains-mono`）与 `lucide-vue-next` 矢量图标；Markdown 围栏代码块语言标与一键复制（含 `frontend/tests/unit/markdown.spec.ts`）、Assistant 回答悬停复制、成果禅模式阅读弹窗及任务资料上下文构成条。

### Changed

- 全站重构为 Alabaster Studio（暖白纸面浅色默认）+ Obsidian Slate（深空石墨暗色）双主题与深钴蓝 + 实体语义色体系；实施展示面富表现力 / 阅读面零干扰的双动效语域。
- 页面重构为差异化原型：去方框开放式今日工作室桌面（`HomeView`）、三栏沉浸任务工作台（`TaskView` + `TaskSourcesPane` / `TaskInspectorPane`）、项目档案页（`ProjectDetailView`）、高密度索引页（`Tasks / Projects / Library / Artifacts`）、分栏技能库（`SkillsView`）、分节与视觉主题切换设置页（`SettingsView`）与 404 页面（`NotFoundView`）。
- 重构文件预览中的 `FileIndexCard`：采用无框横向双区（4 阶段管线、PDF 文本层/OCR/失败比例构成条与切片密度遥测），移除生硬白框算式与硬编码色值。
- 优化工作台信息密度：合并对话顶部 Token 与上下文状态条、单系列成果头合并并自动剔除重复正文首行 `# Title`、`UiTable` 支持选中行高亮、全站去除冗余英文小标并统一双声部排版。
- 应用版本号（`backend/app/main.py`、`frontend/package.json`、`SettingsView.vue`）、全套项目文档与 README 展示截图统一更新至 `v0.6.0`。

### Fixed

- 修复 `frontend/src/utils/markdown.ts` 中 `escapeHtml` 先转义 `>` 导致引用块（`blockquote`）无法渲染的缺陷，并补齐分割线与斜体解析。
- 修复暗色主题作用域 CSS 误作用透明度、新建成果后检查器未自动刷新以及项目档案创建时间中文折行问题。

### Removed

- 删除零引用的历史遗留组件：`TiltCard.vue`、`PageHeader.vue`、`KnowledgeProgressDock.vue`。

### Verification

- 后端 SQLite：`233 passed`（`pytest -m "not postgres"`）；前端单测：`98 passed`（Vitest）；`vue-tsc` + `vite build` 通过；Playwright E2E 核心闭环 `2 passed` 并完成浅/暗双主题视觉核验。

## [0.5.1] - 2026-12-13

> Phase 7「知识库与数据治理」的补丁版本；主题不变。

### Added

- RAG 混合召回：独立词法通道（精确字母数字 token + 中文 bigram），与向量通道经 RRF 融合后取 top20；精确编号不再被 top_k 截断。
- `backend/tests/test_rag_retriever.py`：4 条用例（编号区分、低向量分词法捞回、零匹配保持顺序、rrf_k 校验）。
- [docs/adr/](adr/README.md)：14 条架构决策记录（含 6 条 RAG + 1 条知识库队列）；新增 ADR-0014 记录词法通道。
- 本 CHANGELOG；阶段归档 `docs/archive/phase-1-4..7/`。

### Changed

- RRF 常数 `k` 从硬编码 60 提为 `RAG_RRF_K` 配置（默认 60）。
- 前端拆分：ChatPanel → chat/ChatComposer + chat/ChatMessageList；FilePreviewModal → file-preview/FileIndexCard + FileChunksPanel。
- [docs/ROADMAP.md](ROADMAP.md) 瘦身为「阶段总览 + 版本表 + 已交付摘要 + 后续候选」；README 界面预览更新为当前 UI 截图。
- E2E 用例对齐当前 Home 布局（移除已删除的 activity-card 断言）。

### Fixed

- 词法 bigram 对 `CS301` / `CS201` 的 50% 误匹配（拆分为精确 token + 中文 bigram）。
- Docker 生产环境上传大小与后端限制不一致。

### Removed

- `DESIGN.md` / `docs/UI_GUIDE.md` 及其引用（当前 UI 为过渡期，见 [ADR-0013](adr/0013-transitional-ui.md)）。
- 本地与 GitHub 的 `v0.1.0-mvp` / `v0.2.0-mvp` / `v0.3.0-mvp` tag；版本以 ROADMAP 版本表为准。

### Verification

- SQLite 232 / Postgres 62 / 前端单测 88 / E2E 3（1 skipped real-model）。
- 15 条评测基线（词法通道改动前）：Recall@20 13/15（86.7%）、context 14/15（93.3%）、MRR 0.3527 / context MRR 0.3933；改动后待复测。

## [0.5.0] - 2026-12-01

### Added

- Word（.docx）与 Excel（.xlsx）接入，统一转换为 Markdown。
- Markdown 统一中间表示与结构分块（heading / paragraph / list / table / code / math / table_page）。
- 知识库队列：PostgreSQL SKIP LOCKED、worker 心跳、失联回收、页级进度、text/OCR 分流。
- 切片 HITL：切片列表 / 编辑重嵌入 / QA 补丁 / 删除；重索引保留人工切片。
- Library 进度浮窗：阶段、页数、分流、切片进度、失败原因与建议、取消/重试。

### Changed

- 分块改为结构优先 + 递归兜底：800 字目标、200 字最小、4000 字硬上限、80 字重叠。
- PDF 表格页按行切到 900 字，避免整页向量稀释。
- 向量继续以 JSON 存 PostgreSQL，不引入 pgvector。

### Removed

- 文档标签 / 文档画像：删除 `file_profiles` 表与 `tag` 阶段（迁移 `u1v2w3x4y5z6`）。

### Fixed

- `.doc` / `.xls` 显式 415，并提示另存为 `.docx` / `.xlsx`。
- OCR 页图按像素上限降采样，避免 VLM 返回空文本。
- 失败任务返回失败码 + 中文重试建议；取消 ≠ 失败。

### Verification

- SQLite 228 / Postgres 62 / 前端单测 88 / E2E 3。
- 15 条评测：Recall@20 13/15（86.7%）、context 14/15（93.3%）、MRR 0.3527 / context MRR 0.3933。

## [0.4.0] - 2026-11-29

### Added

- PDF 页级 OCR（Qwen3-VL）：页图覆盖率 ≥ 70% 走 OCR，保存 `page_text / page_no / text_source / confidence`。
- Citation：上下文编号 `[S#]`、服务端校验、前端跳页。
- RAG 完整链路：分片 → bge-m3 索引 → 召回 → 重排 → 生成。
- 15 条固定评测集与 `scripts/eval_rag.py`。

### Verification

- Recall@20 86.7%、context recall 93.3%；Q15（跨页课程表）为已知缺口。

## [0.3.0] - 2026-11-24

### Added

- Artifact 一键导出到 Global Library（内容寻址，重复导出复用同一 File）。
- 聊天上下文清空/恢复 + 界面分界线（`context_start_sequence`）。
- 内置「流程沉淀」元 Skill：四段式技能卡。
- 项目私有文件上传（`owner_project_id` + `is_temporary`，交付后补充）。

### Changed

- `CHAT_HISTORY_LIMIT` 默认 80 条消息，可通过环境变量调整。

### Fixed

- 文件读取/解析移入线程池，可配置超时，超时显式失败。
- 统一日志与 request-id，Key/Token 脱敏。
- Postgres 集成测试覆盖迁移、外键、约束、downgrade。

## [0.2.0] - 2026-11-22

### Added

- Workspace / Project / Task / File 与文件继承、引用。
- Provider 适配（OpenAI / DeepSeek / Ollama）与流式响应。
- 确定性 Execution Pipeline、状态机、Scheduler、快照、Artifact 版本、Skill、受控工具、SSE。
- Home 统计、Project Overview、Library 筛选、运行历史。
- Docker 交付、备份/恢复、E2E、文件预览、临时文件单轮化。

## [0.1.0] - 2026-11-22

### Added

- MVP 早期快照：基础闭环雏形（Phase 1–4 完成基线之前）。

## 版本与提交

| 版本 | 日期 | 参考提交 |
|---|---|---|
| v0.1.0-mvp | 2026-11-22 | `de08b8d` |
| v0.2.0-mvp | 2026-11-22 | `9bfb8ba` |
| v0.3.0（tag `v0.3.0-mvp`） | 2026-11-24 | `ba4fdcf` |
| v0.4.0 | 2026-11-29 | `9792096` |
| v0.5.0 | 2026-12-01 | `50415ac` |
| v0.5.1 | 2026-12-13 | `3b5cd56` |
| v0.6.0 | 2026-12-14 | `b17e4bc` |
| v0.6.1 | 2026-12-15 | `4a38187` |
