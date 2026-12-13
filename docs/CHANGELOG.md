# CHANGELOG

> 本文件记录每个版本的用户可见变更。版本号以 [docs/ROADMAP.md](ROADMAP.md) 的版本表为准；v1.0.0 前不打 Git tag。
> 格式参考 Keep a Changelog；每个阶段的完整规格见 [docs/archive/phase-N/](archive/)。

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
