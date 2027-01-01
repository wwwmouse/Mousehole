# CHANGELOG

> 本文件记录每个版本的用户可见变更。版本号以 [docs/ROADMAP.md](ROADMAP.md) 的版本表为准；自 `v1.0.0` 起正式打 Git tag。
> 格式参考 Keep a Changelog；每个阶段的完整规格见 [docs/archive/phase-N/](archive/)。

## [1.0.0] - 2027-01-01

> **首个正式版本（Alembic head `w3x4y5z6a7b8`）**：完成全栈安全与并发硬化、修复 RAG 与临时/未索引附件混用静默丢弃、实装整项目 `.zip` 便携导出（反数据锁定）、升级 7 个高星开源范式内置 Skill，并补齐纯云/混合/全本地部署指南、历史 Token 软预算裁剪与 Docker 非 root `setpriv` 降权健康检查。

### Added

- **整项目便携导出（`.zip`，反数据锁定）**：
  - 新增 [`backend/app/modules/project/exporter.py`](../backend/app/modules/project/exporter.py) 与 `GET /api/v1/projects/{project_id}/export`（`application/zip`、`attachment`、`X-Content-Type-Options: nosniff`、`Cache-Control: no-store`）；
  - 导出包包含 `manifest.json`（Schema 1.0，`secrets_included: false`）、`README.md`、`files/`（项目关联与任务额外引用的原文件，防路径穿越与重名去重；缺失底层文件显式记录 `missing_blob` 与 `warnings`）、`tasks/<NN>-<任务名>/conversation.md`（排除系统提示与密钥）、`tasks/<NN>-<任务名>/artifacts/<系列>/v<N>.md`（全部历史版本 + 引用快照）与 `citations/index.json`；
  - 前端 `ProjectDetailView.vue` 新增「导出项目 (.zip)」按钮与 180s 超时流式下载封装。
- **内置 Skill 库升级（7 个高质量中文工作流）**：
  - 在 `skill/registry.py` 与 `skill/service.py` 新增 6 个源自高星开源项目（`anthropics/skills` Apache-2.0、`danielmiessler/fabric` MIT）并深度适配 mousehole `[S#]` 引用与 `save_artifact` 闭环的内置 Skill：`文档协同撰写`、`结构化汇报与通告`、`长文精华提炼`、`学术论文精读`、`多方案对比评估`、`会议纪要与行动项`（连同原有 `流程沉淀` 共 7 个），并在启动时自动安全退场早期未挂载附件的 2 个简陋 MVP 占位 Skill（`多文档分析`、`内容摘要`）。
- **活动任务部分唯一索引迁移（`w3x4y5z6a7b8`）**：
  - 新增可逆 Alembic 迁移 `w3x4y5z6a7b8_v094_active_job_unique_indexes.py`，为 `index_jobs(file_id)` 与 `ocr_jobs(file_id)` 建立 `WHERE status IN ('pending', 'running')` 部分唯一索引（`uq_index_jobs_active_file` / `uq_ocr_jobs_active_file`），从数据库底层防止同文件并发入队撞车。
- **首次上手体验与文档补全**：
  - `ChatPanel.vue` 无模型提示条补充一键「前往设置」链接；`README.md` 补充「纯云端 / 混合 / 全本地配置对照表 + 3 分钟首次使用路径 + FAQ 5 问」。
- **新增回归测试**：后端新增 `test_v094_hardening.py`（19 项）、`test_project_export.py`（3 项）及 `test_chat_context.py` 混合附件 4 项；前端新增 `apiClient.spec.ts`、`useTaskWorkspace.spec.ts`、`knowledgeStore.spec.ts`、`directives.spec.ts`、`projectExport.spec.ts`、`ModalAndTabs.spec.ts`、`ActivityCenter.spec.ts`。

### Changed

- **全栈安全与并发硬化**：
  - **后端**：`GET /files/{id}/raw` 强制 `X-Content-Type-Options: nosniff` + `CSP: default-src 'none'; sandbox` 且 HTML/SVG 强制 `attachment`（阻断 Stored XSS → 本地 MCP RCE）；`url_importer.py` 补全 `not ip.is_global` + IPv6 映射解包 + IP Pinning 防 DNS Rebinding + 30s 总耗时上限；`chat_prompts.py` 用 `<document_context>` 隔离不可信文档并声明非指令边界；MCP `stdio` / HTTP 响应统一 4 MiB 上限并支持对话中途策略实时复查；`rag/queue.py` 租约续约/切阶段改为原子条件 `UPDATE ... WHERE id=:id AND status='running' AND locked_by=:worker_id`；`chat_turn.py` 补齐历史消息 Token 软预算裁剪（保留至少最近 2 条）与早断连审批清理（`aclosing` / `try-finally`）；`main.py` 收窄 `ConnectionError` 处理并补兜底 500 JSON envelope；SQLite 单测开启 `PRAGMA foreign_keys=ON`。
  - **前端**：`markdown.ts` 禁外链 `<img>` 自动请求、KaTeX 增 `maxSize/maxExpand` 限制并隔离多消息脚注 ID；`nginx.conf` 补全 CSP 与安全响应头；`useChatStream.ts` / `ChatPanel.vue` 修复切页未中止 SSE 并加路由离开守卫；`sse.ts` / `api/chat.ts` 兼容 `\r\n` 分帧与空闲超时；`api/client.ts` 超时覆盖响应体读取并拦非 JSON 200；`useTaskWorkspace` / `useFilePreview` / `stores/knowledge` 修复竞态、重置默认模型与轮询退避；`main.ts` 移除全局 `katex.min.css` 首屏预加载（立省 ~292 KB）；`Modal.vue` 迁移至 `reka-ui` `Dialog`；`ArtifactsView.vue` 移除浏览器「打印 / PDF」按钮以与 `TaskArtifacts.vue` 保持 DOCX / Markdown 统一口径；`contract.check.ts` 升级为 67 个 DTO 递归结构类型校验；重写过时的 `frontend/README.md` 并清理 `ChatMessageList.vue` 残留旧文案及开发页 `public/cleanup.html`。
  - **部署与运维**：拆分 `backend/requirements-dev.txt`；`backend/Dockerfile` 改为启动修复挂载卷权限后以 `setpriv` 立即降权至非 root `appuser`（UID 1000）运行并内置 `HEALTHCHECK`；`docker-compose.yml` 令前端等待后端 `service_healthy`；`backup.*` / `restore.*` 支持安全读取 `.env` 并对齐清理行为。
- **版本号统一升级至 `1.0.0`**：同步 `VERSION`、`backend/app/core/version.py`、`frontend/package.json`、`frontend/package-lock.json`、OpenAPI 契约（`openapi.json` / `openapi.generated.ts`）与全套 living 文档。

### Fixed

- 修复配置任意 MCP 连接器后 `GET /api/v1/health/diagnostics` 对 Pydantic `McpServerRead` 调用 `.get("enabled")` 导致的必现 500 崩溃。
- 修复在设置页热切换 Embedding 模型后入库切片仍写入静态 `.env` 模型名导致的向量检索永久降级，以及无 API Key 本地自定义模型（LM Studio / vLLM）聊天报 `ProviderNotConfiguredError`。
- 修复全局资料库快查（`POST /api/v1/rag/search`）未过滤软删除、Task 临时与 Project 私有文件的数据隔离问题。
- 修复已索引文档（≥20 切片）与新上传临时附件 / Skill 附件 / 未索引文件混用时，RAG 分支静默丢弃未索引附件的问题（改为按剩余预算续编 `[S#]` 补充注入并对超大/失败文件显式降级提示）。

### Verification

- 版本与 OpenAPI 契约：`scripts/check_version.py` → `OK: 版本号一致 (1.0.0)`；`scripts/export_openapi.py --check` → `OK: OpenAPI Schema 一致`；`frontend npm run api:check` → `OK: openapi.generated.ts 与 openapi.json 一致`。
- 后端 SQLite（`PRAGMA foreign_keys=ON`）：`333 passed, 51 deselected (26.98s)`。
- 后端 PostgreSQL 16 实库：`51 passed, 333 deselected (6.57s)`（含 `w3x4y5z6a7b8` 部分唯一索引存在性、升降级往返与零 schema drift 校验）。
- 前端：`vue-tsc --noEmit`（含 67 个 DTO 结构化契约校验）0 错误；`vitest run` `26/26 files, 180 passed (2.24s)`；`vite build` 通过（`dist/index.html` 0 个 `vendor-katex` 预加载）。
- Playwright E2E：Mock E2E（`core-flow.spec.ts`）`3 passed`；真实后端全栈冒烟 E2E（`scripts/run_fullstack_e2e.py`）`1 passed`。
- Docker 冷启动实测：`docker compose up -d --build` 全量重建通过，`mousehole-backend` 健康检查进入 `healthy` 且 PID 1 运行于非 root `Uid=1000 / Gid=1000`；`http://localhost:8090/` 返回 `200`（带 `CSP` 与 `X-Content-Type-Options: nosniff`），`http://localhost:8090/api/v1/health` 与 `http://127.0.0.1:8000/api/v1/health` 均返回 `{"status": "ok", "app": "mousehole", "version": "1.0.0", "database": "ok"}`。

## [0.9.3] - 2026-12-24

> 前端工程硬化、Atelier 精致度升级与专业渲染内核（零数据库迁移，Alembic head 保持 `v2w3x4y5z6a7`）：OpenAPI 前后端类型契约自动生成与 CI 防漂移、`reka-ui` 无头原语与全站原生 `<select>` 清零、`markdown-it` + KaTeX + 按需 `highlight.js` 出版级渲染内核、4 个逻辑超载 SFC 定向拆解，以及真实后端联调全栈 Playwright E2E 入 CI。

### Added

- **OpenAPI 类型契约自动生成与防漂移门禁**：
  - 新增 [`scripts/export_openapi.py`](../scripts/export_openapi.py)（支持导出键顺序确定的 `frontend/src/api/openapi.json` 及 `--check` 校验模式，无需 DB 或网络）；
  - 新增开发依赖 `openapi-typescript`、`frontend/scripts/check-openapi.mjs`、`api:gen` / `api:check` 脚本，生成 [`frontend/src/api/openapi.generated.ts`](../frontend/src/api/openapi.generated.ts)；
  - 保留 `endpoints.ts` 手写轻客户端不变，新增零运行体积编译期校验文件 [`frontend/src/api/contract.check.ts`](../frontend/src/api/contract.check.ts)（通过 `Enforce<CheckSchema<...>>` 双向校验核心 REST DTO 与可空性，漂移时 `vue-tsc` 必报错）；
  - `.github/workflows/ci.yml` 增加 `export_openapi.py --check` 与 `npm run api:check` 门禁。
- **Atelier 无头原语（`reka-ui`）**：在 `frontend/src/components/ui/` 新增并导出 `UiSelect.vue`（兼容空字符串选项哨兵映射、分组、禁用态、无障碍 `aria-label`、Portal 防裁切与选中对勾）、`UiTooltip.vue`（`App.vue` 顶层包裹 `TooltipProvider`）、`UiPopover.vue`、`UiSkeleton.vue`；样式统一收口 `frontend/src/styles/main.css` 语义 CSS 变量，无新增 `:global(html[data-theme=...])` 规则。
- **出版级 Markdown 渲染内核（`markdown-it` + `katex` + 按需 `highlight.js`）**：
  - 新增 [`frontend/src/utils/markdownMath.ts`](../frontend/src/utils/markdownMath.ts)（行内 `$...$` 与块级 `$$...$$`，`throwOnError: false`，严格防 `$100`、`$50 - $80` 与独立货币吞没后续公式的 Pandoc 守卫）；
  - 新增 `frontend/src/types/markdown-it-footnote.d.ts`，本地打包 `katex/dist/katex.min.css` 与字体（无外链 CDN）；
  - 按需注册 `highlight.js/lib/core` 16 种常用语言（`python`/`typescript`/`javascript`/`json`/`bash`/`sql`/`yaml`/`xml`/`css`/`markdown`/`diff`/`go`/`rust`/`java`/`c`/`cpp`），支持嵌套列表、只读任务清单、脚注、含平衡括号 URL、表格 `<br>` 与 `[S#]` 引用跳过代码/公式；
  - `main.css` `@media print` 增加代码块与 KaTeX 浅底高对比打印样式。
- **真实后端联调全栈 Playwright E2E 入 CI**：新增零新依赖本地 Fake OpenAI 桩 [`scripts/fake_openai_server.py`](../scripts/fake_openai_server.py)、隔离临时环境启动脚本 [`scripts/run_fullstack_e2e.py`](../scripts/run_fullstack_e2e.py) 与 [`frontend/e2e/fullstack-smoke.spec.ts`](../frontend/e2e/fullstack-smoke.spec.ts)（真实 FormData 上传 → 索引 → 建 Project/Task 绑文件 → SSE `save_artifact` + `[S1]` 引用 → 刷新恢复 + KaTeX → `.docx` 导出 `PK` 魔数校验 → Library 全文检索命中）；`.github/workflows/ci.yml` 新增 `fullstack-e2e` job（保留原 `frontend-e2e` Mock job）。
- **新增与扩充测试**：扩充 `markdown.spec.ts`（22 项），新增 `UiSelect.spec.ts`（6 项）、`SettingsSections.spec.ts`（5 项）、`LibrarySearchPanel.spec.ts`（4 项），并在 `backend/tests/test_artifact_export.py` 新增任务清单与块级公式 DOCX 导出单测。

### Changed

- **全站 8 个文件 12 处原生 `<select>` 全面替换为 `UiSelect`**（`TasksView`、`SettingsView`/`RuntimeServicesSection`、`TaskInspectorPane`、`ArtifactDiffPanel`、`TaskView`、`LibraryView`、`McpServerModal`、`ModelControls`），扫描确认 `frontend/src` 原生 `<select>` 残留为 0；核心列表/详情首次加载态换用 `UiSkeleton`，高频图标操作按钮（含 `AppShell` 侧边栏/顶栏与 `ActivityCenter`「后台任务中心」）全面统一为 `UiTooltip`（`TaskView` 资料栏/检查器采用动态「收起/展开」提示文案）。
- **首页 7 日柱状图悬浮数据卡升级**：`StatsBarChart.vue` 与 `HomeView.vue` 将单行胶囊提示升级为结构化 Atelier 悬浮数据卡（日期/星期、`今日`/`峰值` 标签、语义圆点与等宽数值、输入/输出或占比明细、边界对齐与非悬停柱体降暗聚焦联动）。
- **Markdown 渲染与 DOCX 导出增强**：保持 `renderMarkdown` / `escapeHtml` / `stripDuplicateHeading` 外部签名不变，`html: false` 与严格 `validateLink` 白名单不变；`backend/app/modules/artifact/docx_exporter.py` 支持任务清单（`☑` / `☐`）与块级公式（`$$...$$`）清晰导出。
- **定向拆解 4 个逻辑超载 SFC**（`vite.config.mjs` 同时配置 `manualChunks` 拆分 `vendor-katex` / `vendor-hljs` / `vendor-markdown` / `vendor-reka`）：
  - `SettingsView.vue`（`1,202 → 804` 行 / script `402 → 288` 行）→ 拆出 `ProviderSettingsSection.vue`（395 行）、`RuntimeServicesSection.vue`（243 行）、`DiagnosticsSection.vue`（120 行）；
  - `FilePreviewModal.vue`（`800 → 337` 行 / script `511 → 66` 行）→ 抽出 `composables/useFilePreview.ts`（558 行）；
  - `TaskView.vue`（`844 → 462` 行 / script `466 → 77` 行）→ 抽出 `composables/useTaskWorkspace.ts`（514 行）；
  - `LibraryView.vue`（`911 → 869` 行 / script `319` 行）→ 拆出 `components/library/LibrarySearchPanel.vue`（167 行）。
- **版本号统一升级至 `0.9.3`**：同步 `VERSION`、`backend/app/core/version.py`、`frontend/package.json`、`frontend/package-lock.json` 与 living 文档（`ROADMAP.md`、`ARCHITECTURE.md`、`README.md`）。

### Verification

- 版本与 OpenAPI 契约：`scripts/check_version.py` → `OK: 版本号一致 (0.9.3)`；`scripts/export_openapi.py --check` → `OK: OpenAPI Schema 一致`；`frontend npm run api:check` → `OK: openapi.generated.ts 与 openapi.json 一致`。
- 静态审计：全量 Python AST 审计（扫描 191 个文件，含 3 个新脚本）`issues=0`。
- 后端 SQLite：仓库根目录 `299 passed, 51 deselected (34.54s)`；`backend/` 目录 `299 passed, 51 deselected (30.95s)`。
- 后端 PostgreSQL：`51 passed, 299 deselected (18.07s)`（`mousehole_test` 实库运行）。
- 前端：`vue-tsc --noEmit`（含 `contract.check.ts` 严格双向校验）0 错误；`vitest run` `19/19 files, 147 passed (4.67s)`；`vite build` 通过（`5.98s`）。
- 主要产物 chunk 体积：`index` `97.61 kB`（gzip `31.33 kB`）、`TaskView` `100.89 kB`（gzip `32.36 kB`）、`vendor-hljs` `93.13 kB`（gzip `29.49 kB`）、`vendor-markdown` `111.31 kB`（gzip `44.49 kB`）、`vendor-reka` `201.06 kB`（gzip `70.54 kB`）、`vendor-katex` `261.86 kB`（gzip `77.88 kB`）。
- Playwright E2E：Mock E2E（`core-flow.spec.ts`）`3 passed (11.9s)`；真实后端全栈冒烟 E2E（`scripts/run_fullstack_e2e.py`）`1 passed (10.2s)`（真实 `/v1/embeddings` 与双轮流式 `/v1/chat/completions` 全链路通过）。

### Post-release Hardening & Polish (2026-12-28 – 2026-12-29)

- **安全、数据一致性与交付硬化**：统一 `backup.sh`/`restore.sh` 与 `backup.ps1`/`restore.ps1` 跨平台备份格式（默认排除 `data/` 密钥，产出 `database.sql + storage.tar.gz + 无 BOM manifest.json`）；补齐 `mcp_config.json` 写入与启动期三处密钥配置文件 `0600` 权限收紧及加锁唯一临时文件原子写；文件删除与清理补查 `SkillFile` 引用（返回 `409`）且 `list_skill_files` 过滤已软删文件；收紧 MCP `openWorldHint=true` 与远程 HTTP 连接器默认策略为 `ask`（防文档 Prompt Injection 借直通工具外发数据）；新增 `backend/requirements.lock`、MIT `LICENSE`、`.gitattributes` 与 `VITE_ESBUILD_FALLBACK=1` 显式开关。
- **RAG 并列枚举拆句与 40 题跨文档高压集全量复测**：
  - `backend/app/modules/rag/query.py` 新增领域无关的顿号并列枚举拆句（识别 `分别/各自/依次` 并保留复合专有名词），配合多跳配额保护修复 `X01` 三实体并列漏召回；
  - 对 2 份评测 PDF 重索引后（培养方案 `heading_path` 覆盖率 `0.0% → 98.2%`，学生手册 `98.8% → 100.0%`），以 `deepseek/deepseek-flash`（`--max-tokens 4096`）复测 40 题对比 `v0.9.1` 基线：**检索层全线满分**（`recall@5/10/20 = 1.0`、`context_recall = 1.0`、`multihop_full_context_recall = 0.875 → 1.0 (8/8)`，`retrieval_latency_ms_p50 = 252.92ms → 245.87ms`）；`X01`、`M01`、`X02` 全部达到 `grounded` 且 `kw = 1.0`，`avg_keyword_coverage = 0.9500 → 0.9714`（34/35 题满分，`citation_valid_rate = 1.0`、`invalid_source_rate = 0.0`、`refusal_accuracy = 1.0`）；后端 SQLite 单测 `305 passed`。
- **README 界面预览与成果画布精修**：将 `README.md` 与 `docs/assets/` 升级为统一浅色 Alabaster Studio 主题的 5 张高清截图（1 张 `Task` 三栏工作台全宽主图 + `Home` / `Library 全局内容快查` / `Tools MCP 工具库` / `引用溯源与切片治理` 2×2 网格），移除旧版 `all-tasks.png` 与 `projects.png`；修复 Markdown 任务清单行内代码与引用被 Flex 挤列问题，精简 `TaskArtifacts` 头部工具栏与导出菜单（保留 `Word 文档 .docx` / `Markdown .md`，移除无直接生成能力的 PDF 打印项）。

## [0.9.2] - 2026-12-22

> 定位收口与架构减法（[ADR-0022](adr/0022-personal-workspace-focus-and-single-track-chat.md)）：全面单轨化至流式工作模式 Chat、补齐 Artifact 引用快照与零重依赖 DOCX/PDF 导出、轻量化热配置（自定义 OpenAI 兼容 Provider + Embedding/OCR 脱离 Ollama 强绑定 + 健康诊断 + Linux/macOS 备份脚本）、全局资料库内容快查 + PDF 跨页 `heading_path` 继承 + 多跳配额、定向拆分 3 个巨型 SFC、版本号单一事实源与 Playwright Mock E2E 接入 CI。

### Added

- **ADR-0022 与版本号单一事实源**：新增 [`docs/adr/0022-personal-workspace-focus-and-single-track-chat.md`](adr/0022-personal-workspace-focus-and-single-track-chat.md)（取代 ADR-0017 与 ADR-0002）；新增根级 `VERSION`（`0.9.2`）、`backend/app/core/version.py`、`scripts/check_version.py`（已接入 CI）；`SettingsView.vue` 直接导入 `package.json` 版本号。
- **Artifact 引用快照、消息一键转存与 DOCX / PDF 打印导出**：
  - Alembic 迁移 `v2w3x4y5z6a7` 为 `artifacts` 新增可空 `citations` JSON/JSONB 列；
  - `save_artifact` 工具自动提取当前轮已校验引用写入 `citations`；编辑/改写生成新版本自动继承当前引用；
  - 新增 `POST /api/v1/tasks/{task_id}/artifacts/from-message` 与前端助手消息「存为成果」按钮；
  - 新增 [`backend/app/modules/artifact/docx_exporter.py`](../backend/app/modules/artifact/docx_exporter.py)（基于已安装的 `python-docx`，零新增依赖，支持标题/粗斜体/行内代码/列表/表格/代码块/文末参考来源）与 `GET /api/v1/artifacts/{artifact_id}/export?format=docx|md`；
  - `frontend/src/styles/main.css` 新增 `@media print` 纸面打印样式与「打印 / PDF」按钮；`TaskArtifacts` 与 `ArtifactsView` 支持直接点击 `[S#]` 跳转原文页/切片高亮。
- **自定义 OpenAI 兼容 Provider、Embedding/OCR 热配置、健康诊断与运维脚本**：
  - `model/config.py` & `api/v1/providers.py` 新增常用模板（硅基流动 / OpenRouter / 阿里云百炼 / LM Studio / vLLM）及 `POST /providers`、`DELETE /providers/{name}`（内置项受保护）；
  - 新增 `model/runtime_services.py`（`data/runtime_services.json`，POSIX 下 `chmod 0600`）与 `GET/PUT /api/v1/settings/services`；`rag/embeddings.py` 同时支持 Ollama（`/embed`、`/embeddings`）与标准 OpenAI `/v1/embeddings`（含 Bearer Auth 与 `index` 排序）；`vlm_ocr.py` / `ocr/service.py` 接入热配置；切换 Embedding 协议/模型时显式提示重建索引；
  - 新增 `GET /api/v1/health/diagnostics` 一键检测 DB / 默认模型 / Embedding / OCR / MCP；新增 `scripts/backup.sh` 与 `scripts/restore.sh`。
- **全局资料库内容快查与 RAG 精准补短板**：
  - 新增 `POST /api/v1/rag/search`（`rag_service.search_library`），在全库已索引文件中优先混合召回，Embedding 不可用或模型不匹配时自动降级纯词法检索并显式提示；`LibraryView` 新增「按文件名 / 搜全文内容」切换与「带命中文件新建任务」，`CommandPalette`（`Ctrl+K`）接入全文检索分组；
  - `pdf_router.py` 新增 `extract_pdf_toc_headings()`，`markdown_blocks.py` / `structure_chunker.py` 支持 TOC 与纯文本中文/编号章节跨页继承并保留至 `BLOCK_TABLE_PAGE`；
  - `rag/query.py` 增加通用条件复合问句拆分，`rag/retriever.py` 为多子查询增加每跳最低召回配额保护。
- **前端「按 Skill 一键发送」与 CI 升级**：`ChatComposer` / `ChatPanel` 新增选中 Skill 后一键切换工作模式发送入口；`.github/workflows/ci.yml` 新增 `scripts/check_version.py` 校验与 `frontend-e2e`（Playwright Mock API `core-flow.spec.ts`）job；`playwright.config.ts` 新增 `webServer` 自举静态预览并按 `CI` 自动切换 Chromium/Edge。
- **新增后端测试**：`backend/tests/test_artifact_export.py`、`backend/tests/test_v092_services_and_search.py`。

### Changed

- **彻底移除旧 Execution 与进程内 Scheduler（一步到位）**：删除 `backend/app/modules/execution/`、`api/v1/executions.py`、4 个纯执行测试文件、`frontend/src/api/execution.ts`、`RunProgress.vue`、`useExecutionProgress.ts`、`executionProgress.spec.ts`；Alembic `v2w3x4y5z6a7` 归一化历史 `source_type='execution' → 'chat'`，删除 `artifacts.source_execution_id` 与 `execution_file_snapshots` / `execution_steps` / `executions` 三表（含完整可逆 downgrade）；首页统计 `StatsOverview` 改用 `artifact_count`。
- **定向拆分 3 个巨型 SFC**：
  - `TaskArtifacts.vue`（`1,527 → 779` 行）→ 拆出 `ArtifactReaderEditor.vue`、`ArtifactDiffPanel.vue`、`ArtifactRewriteModal.vue`；
  - `ToolsView.vue`（`1,030 → 495` 行）→ 拆出 `McpServerCardList.vue`、`McpToolPolicyTable.vue`；
  - `FilePreviewModal.vue`（`948 → 797` 行）→ 拆出 `FileContentPane.vue`。
- **Living 文档口径清理**：同步 `AGENTS.md`、`README.md`、`ARCHITECTURE.md`、`DATA_MODEL.md`、`ROADMAP.md` 至 `v0.9.2`，移除易过期的硬编码用例数，明确 PostgreSQL JSON 向量规模红线（20,000 切片 / P95 800ms）。

### Verification

- 版本校验：`python scripts/check_version.py` → `OK: 版本号一致 (0.9.2)`。
- 静态审计：全量 Python AST 审计（扫描 188 个文件及 52 个改动/新增文件）修复 `scripts/bench_rag_retrieval.py:41` `B905` 与 `url_importer.py` / `mcp/client.py` 2 处 `E402` 后 0 真实告警。
- 后端 SQLite：仓库根目录 `298 passed, 51 deselected (24.65s)`；`backend/` 目录 `298 passed, 51 deselected (23.96s)`。
- 迁移验证：SQLite 临时库实跑 `v2w3x4y5z6a7` 升降级往返（`u1v2w3x4y5z6 → v2w3x4y5z6a7 → u1v2w3x4y5z6 → v2w3x4y5z6a7`）通过。
- PostgreSQL 实库测试：`51 passed, 298 deselected (8.35s)`（`mousehole_test` 实库运行，含 `v2w3x4y5z6a7` 升降级往返、全库降级回 `base` 与零 schema drift 校验）。
- 前端：`vue-tsc --noEmit` 0 错误、`vitest run` `16/16 files, 120 passed (901ms)`、`vite build` 通过（2.52s）。
- Playwright Mock E2E（`core-flow.spec.ts`）：`3 passed (6.7s)`。

## [0.9.1] - 2026-12-21

> Phase 10 后续补丁：默认非思考视觉 OCR 模型与失败页重解析闭环、`EmbeddingClient` 进程级连接池复用，以及通用双层 RAG 评测基线与 40 题跨文档压测验证（零数据库迁移）。

### Added

- **OCR 开关控制与失败页强制重解析闭环**：新增 `OCR_ENABLED` 环境变量开关（默认开启）与 `POST /api/v1/files/{id}/index?reparse=true` 强制重解析参数；前端 `FileIndexCard` / `FilePreviewModal` 补充「重新解析并索引 / 重新解析」入口（当 `failed_pages > 0` 时仅保留单一主按钮，消除与「重建索引」的重复操作），并新增 [`FileIndexCard.spec.ts`](../frontend/tests/unit/components/FileIndexCard.spec.ts)（4 项挂载组件测试，Vitest `138 → 142 passed`）。
- **通用双层 RAG 评测脚本与离线单测**：升级 [`scripts/eval_rag.py`](../scripts/eval_rag.py)，支持检索层（`Recall@5/10/20`、`MRR`、`context_mrr`、`context_recall`、`multihop_full_context_recall`、分题型统计、embed/retrieval P50/P95 延迟）与生成层（引用落地率、幻觉引用率、拒答准确率、关键词覆盖率）双层评测、`--compare` Diff 对比、`--markdown` 报告导出及 `--max-tokens` 参数（默认 `4096`，兼容思考模型）；新增 [`backend/tests/test_eval_rag.py`](../backend/tests/test_eval_rag.py)（4 项离线单测）。

### Changed

- **默认 OCR 视觉模型切换至非思考变体并补齐诊断**：默认 `OCR_VLM_MODEL` 由 `qwen3-vl:4b` 切换为 `qwen3-vl:4b-instruct`，解决稠密页思考耗尽 4096 上下文导致空返回问题；`vlm_ocr.py` 新增思考耗尽（`finish_reason="length"` 且正文为空）的显式中文诊断；`rag/service.py` 与 `ocr/service.py` 在存在失败页或传入 `reparse=true` 时自动清空旧 `file_pages` 并重新解析。
- **`EmbeddingClient` 连接池复用与优雅回收**：`rag/embeddings.py` 引入线程安全的进程级共享 `httpx.Client` 连接池（保留自定义 `transport` 隔离与单次请求超时），并在 `rag_service.shutdown()` + `main.py` `lifespan` 停机阶段优雅关闭。
- **版本号统一升级至 `0.9.1`**：同步 `backend/app/main.py`、`file/url_importer.py`、`mcp/client.py`、`backend/tests/test_health.py`、`frontend/package.json`、`frontend/package-lock.json`、`SettingsView.vue` 及全套 living 文档（无数据库迁移，Alembic head 保持 `u1v2w3x4y5z6`）。

### Verification

- 后端 SQLite：`314 passed, 62 deselected`（仓库根目录 `28.15s` 与 `backend/` `25.95s` 双路径均通过，`backend/.test-artifacts` 目录为空）。
- 后端 PostgreSQL：`62 passed, 314 deselected in 8.49s`（`mousehole_test` 实库运行）。
- 前端：`vue-tsc --noEmit` 0 错误、`vitest run` `17/17 files, 142 passed`（含 20 项挂载组件测试）、`vite build` 通过（2.82s）。
- 静态审计：全量 Python AST 静态审计扫描 197 个文件 0 告警，`B904` 专项审计 0 告警（待 GitHub Actions `ruff check` 云端核验）。
- 本地双文档 40 题跨文档压测（336 页 / 384 切片，`deepseek/deepseek-flash`，`--max-tokens 4096`）：`recall@5/10/20 = 1.0`、`context_recall = 1.0`、`multihop_full_context_recall = 0.875`、`mrr = 0.8771`、`citation_grounded_rate = 0.9714`（较 `max_tokens=1024` 时的 `0.9143` 提升 `+0.0571`）、`citation_valid_rate = 1.0`、`invalid_source_rate = 0.0`、`avg_keyword_coverage = 0.95`（较 `0.8786` 提升 `+0.0714`）、`refusal_accuracy = 1.0`（5/5）、`embed_latency_ms_p50 = 87.6`、`retrieval_latency_ms_p50 = 252.92`。识别出 2 项后续演进点：PDF 跨页长表缺少 `heading_path` 向下继承（导致 `X02` 思考耗尽）、跨跳检索预算优化（`M01` 漏第 2 跳）。

## [0.9.0] - 2026-12-20

> Phase 10 后续：单循环流式 Agent 重构、供应商特判下沉、前端安全外链/交错流式块/审批防误关，以及挂载级组件测试基线建立（零数据库迁移）。

### Added

- **单循环流式 Agent 决策记录与离线回归测试**：新增 [ADR-0021](adr/0021-single-loop-streaming-agent.md)、[`backend/tests/test_streaming_adapters.py`](../backend/tests/test_streaming_adapters.py)（基于 `httpx.MockTransport` 的 OpenAI SSE 并行多工具分片、DeepSeek 推理/`thinking=False`、Ollama NDJSON 离线夹具）与 [`backend/tests/test_single_loop_chat.py`](../backend/tests/test_single_loop_chat.py)（`work` 无工具单次调用、过渡文本+终答 `\n\n` 拼接、工具轮次耗尽收口、副作用审计不可擦除、架构守卫）。
- **前端安全外链与交错流式渲染**：`markdown.ts` 在 HTML 转义与行内代码保护后、引用替换前安全渲染 `http://` / `https://` 外链（`target="_blank" rel="noopener noreferrer"`，拦截 `javascript:` / `data:` / `vbscript:` / 相对路径）；`useChatStream` 新增 `streamBlocks`（`text | tool | approval`）与 `hasPendingApproval`；`ChatMessageList` 支持按真实顺序交错渲染过渡文本、工具状态与人工审批卡片（兼容旧调用回退布局）；`ChatPanel` 在审批挂起期间绑定 `window` 的 `beforeunload` 防误关提示。
- **前端挂载级组件测试基线（+16 项组件测试，Vitest `118 → 138 passed`）**：引入 `@vue/test-utils` 与 `happy-dom`（`vitest.config.ts` 保持默认 `node` 环境，仅组件测试文件开启 `happy-dom`），新增 [`ToolApprovalCard.spec.ts`](../frontend/tests/unit/components/ToolApprovalCard.spec.ts)（6 项）、[`ChatMessageList.spec.ts`](../frontend/tests/unit/components/ChatMessageList.spec.ts)（5 项）与 [`TaskArtifacts.spec.ts`](../frontend/tests/unit/components/TaskArtifacts.spec.ts)（5 项），并扩充 `markdown.spec.ts` 与 `chatStream.spec.ts`。

### Changed

- **统一模型适配器流式事件契约**：`model/adapters.py` 的 `stream_openai`、`stream_ollama` 与 `stream` / `model_service.stream_chat` 统一支持 `tools` 与 `thinking` 参数，并统一产出 `delta | reasoning | tool_call_delta | finish | usage` 事件；下沉 `supports_reasoning_history(config)` 与 `contains_tool_markup(text)` 能力判定至 `adapters.py`（通过 `model/service.py` 暴露）。保留 `complete_*` 供 Artifact 改写与标记恢复使用。
- **重构 `conversation/chat_turn.py` 为单循环流式编排**：移除所有两段式 `complete_chat` pre-pass、`deepseek` / `ollama` / `openai` 厂商名判断与 `inspect.signature` 反射；所有顶层函数体均控制在 **80 行以内**（最大 74 行）；保留 80 字符原始工具标记缓冲与跨轮次 `"\n\n"` 分隔；`MAX_TOOL_ROUNDS` 用尽后追加 `TOOL_BUDGET_EXHAUSTED_PROMPT` 以 `tools=None` 执行最终流式回答。
- **`ToolRegistry` 增加供应商无关别名**：新增 `ToolRegistry.function_specs()`（委托既有 `openai_specs()`）。
- **版本号统一升级至 `0.9.0`**：同步 `backend/app/main.py`、`mcp/client.py`、`url_importer.py`、`frontend/package.json`、`frontend/package-lock.json`、`SettingsView.vue` 及全套 living 文档（无数据库迁移，Alembic head 保持 `u1v2w3x4y5z6`）。

### Fixed

- **防止后续工具轮次异常抹除副作用审计记录**：仅第 1 轮在尚无任何工具/Artifact/Execution 副作用时允许降级到无工具路径并记入 `degraded`；后续轮次异常绝不再调用 `tool_trace.clear()`，显式通过 `error` 事件与日志保留已产生的 `artifacts`、`executions`、`tools` 与 `degraded`。

### Verification

- 后端 SQLite：`304 passed, 62 skipped`（仓库根目录与 `backend/` 双目录均通过，`.test-artifacts` 残留 0）。
- 后端 PostgreSQL：`62 passed, 304 deselected`（`mousehole_test` 实库运行）。
- 前端：`vue-tsc --noEmit` 0 错误、`vitest run` `16/16 files, 138 passed`（含 16 项挂载组件测试）、`vite build` 通过（3.65s）。
- 架构守卫与静态审计：`chat_turn.py` 零厂商/反射关键字、全函数 `< 80` 行；全量 Python AST 静态审计无真实告警（待 GitHub Actions `ruff check` 云端核验）。

## [0.8.2] - 2026-12-20

> Phase 10 补丁：异步并发事件循环阻塞治理、模型连接池复用、RAG 算法纠偏（剥离硬编码专业词 / 保留 RRF 共识排序）与零依赖检索提速（~3.9×）。

### Added

- **可复现 RAG 混合检索基准脚本**：新增 [`scripts/bench_rag_retrieval.py`](../scripts/bench_rag_retrieval.py)，合成 `1k / 5k / 10k` × `1024` 维切片数据对比旧版纯 Python 与优化实现的 P50 / P95 耗时，并强校验两者 Top-20 排序完全一致。
- **异步非阻塞与 RAG 算法回归测试（+10 项，SQLite 286 → 296 passed）**：新增 [`backend/tests/test_async_nonblocking.py`](../backend/tests/test_async_nonblocking.py)（Chat RAG、Execution RAG 与 `read_task_file` 模拟 400–450ms 耗时期间并发探测 `/api/v1/health` 最大延迟 `< 100ms`，以及 `httpx.AsyncClient` 复用与回收测试），并在 `test_rag_query.py`、`test_rag_retriever.py` 补齐跨领域对比拆句、零硬编码守卫、RRF 重排保序、QA 比例提权、多查询词法平衡与 `math.sumprod` 精度测试。

### Changed

- **三条核心异步路径彻底移出事件循环**：
  - Chat RAG：`api/v1/chat.py` 透传 `session_factory` 至 `prepare_chat_turn` → `build_file_context_async`，在 `asyncio.to_thread` 内打开独立短会话执行 `_try_rag_context`；
  - Execution RAG：`execution/pipeline.py` 将 `rag_service.build_execution_context` 移入 `asyncio.to_thread`（独立会话 + 按 `task.id` 加载）；
  - 内置工具 `read_task_file`：`conversation/tools.py` 将未命中页文本时的读盘与文档解析移入带超时保护的 `asyncio.to_thread`。
- **模型适配器连接池复用**：`model/adapters.py` 改为按当前运行事件循环复用共享 `httpx.AsyncClient`（避免每轮重建 TLS 连接，且兼容多事件循环测试），并通过 `model/service.py::shutdown()` 在 `main.py` `lifespan` 关闭阶段优雅回收。
- **RAG 零依赖检索提速（~3.9×）**：`rag/retriever.py` 改用 Python 3.14 C 层 `math.sumprod` 并预计算 query 与分片向量模长，同时新增 `_CompiledLexicalQuery` 预编译词法查询、对中文 2-gram 直接走 C 层子串匹配（数学完全等价，避免为每片构建 bigram 集合）。实测 1k / 5k / 10k × 1024 维 P95 分别由 `94.82ms / 444.01ms / 904.83ms` 降至 **`27.52ms / 114.42ms / 233.57ms`**（满足 1 万切片 `< 300ms` 目标，暂无需引入 `pgvector`）。
- **版本号统一升级至 `0.8.2`**：同步 `backend/app/main.py`、`mcp/client.py`、`url_importer.py`、`frontend/package.json`、`SettingsView.vue` 及全套文档。

### Fixed

- **剥离 RAG 查询层领域硬编码**：移除 `rag/query.py` 中遗留的计算机学院 6 个专业名与「培养方案」拼接硬编码，改为领域无关的通用对比问句拆分（识别常见对比词与并列连词，跨技术/财报/规章等任意领域均适用）。
- **修复 RRF 排序被 `reranker` 覆写与多查询词法稀释**：`RetrievedChunk` 透传 `rrf_score`；多子查询向量 RRF 权重按 `1/M` 归一以与词法通道 1:1 平衡；`rag/reranker.py` 在存在 `rrf_score` 时保留 RRF 共识排序，并将人工 `qa` 补丁改为比例提权（`× 1.15`），避免无关低分 QA 靠绝对加权压过 Top-1（旧无 `rrf_score` 调用保持兼容）。

### Verification

- 后端 SQLite：`296 passed, 0 warnings`（仓库根目录与 `backend/` 双目录均通过，`.test-artifacts` 残留 0）。
- 后端 PostgreSQL：`62 passed, 0 skipped`（`mousehole_test` 实库运行）。
- 前端：`vue-tsc --noEmit` 0 错误、`vitest run` `118 passed`、`vite build` 通过；`uvicorn` `/api/v1/health` 返回 `0.8.2`；全量 Python AST 静态审计 0 告警。
- 检索基准（`scripts/bench_rag_retrieval.py --runs 5`，dims=1024）：1k P95 `27.52ms`（3.88×）、5k P95 `114.42ms`（3.92×）、10k P95 `233.57ms`（3.90×）。

## [0.8.1] - 2026-12-20

> Phase 10「外部连接能力（MCP Client）」补丁：稳定基线、测试隔离与 CI 门禁、MCP 安全/协议止血与审批跨线程安全修复。

### Added

- **自动化 CI 与根级工具配置**：新增 [`.github/workflows/ci.yml`](../.github/workflows/ci.yml)（覆盖 Ruff 静态检查、仓库根目录与 `backend/` 双路径 SQLite 单测、独立 `postgres:16-alpine` 容器实跑全部 62 项 PostgreSQL 集成测试、以及前端 `typecheck / test:unit / build`）与根级 [`pyproject.toml`](../pyproject.toml)（统一 `pytest` 根目录配置与 Ruff `E/F/B/ASYNC` 规则）。
- **回归测试覆盖（+7 项，SQLite 279 → 286 passed）**：新增 `stdio` 环境变量白名单与高噪声 `stderr`（>128KB）防死锁测试、Streamable HTTP 长连接 SSE 命中即返测试、连接器 `timeout_seconds` 透传测试、`ApprovalManager` 跨线程唤醒测试、工具参数非法 JSON 显式报错测试、`get_settings()` 零建目录副作用测试与 `OLLAMA_BASE_URL` 延迟读取测试。

### Changed

- **测试隔离与启动副作用治理**：移除 `core/config.py::get_settings()` 内的 `ensure_directories()` 隐式建目录副作用（仅在 `lifespan` 启动或落盘时按需创建）；`model/config.py` 改为延迟读取 `ollama_base_url`；`backend/tests/conftest.py` 新增 `autouse` 级 `DATA_DIR` / `STORAGE_DIR` 全局隔离与会话级 `.test-artifacts` 自动清理；`test_default_model.py` 改用 `test_data_root` 避免在根目录残留 `pytest-of-*`。
- **依赖与代码卫生收敛**：`backend/requirements.txt` 显式声明直接使用的 `lxml`，移除零引用的 `langchain-text-splitters`（消除 17 条 `langsmith` 弃用警告），并补齐主版本上限约束；删除 `model/adapters.py` 紧邻的重复 `thinking` 判断与多处无用 import；`execution/scheduler.py` 与 `rag/worker.py` 的正常生命周期日志由 `warning` 收敛为 `info` / `debug`；清理 `test_rag_chunker.py` 与 `scripts/chunk_pdf.py` 的过期 LangChain 引用；统一应用版本号、MCP `CLIENT_INFO`、`url_importer.py` User-Agent 与 `README.md` 至 `0.8.1`。

### Fixed

- **MCP `stdio` 凭证泄漏与管道死锁防护**：`_StdioSession` 改为最小系统环境变量白名单 + 用户显式 `env` 叠加，杜绝将后端 `DATABASE_URL`、模型 API Key 等敏感环境变量透传给第三方子进程；启动后台任务并发排空 `stderr`（保留尾部 4KB 环形缓冲供报错诊断），避免高噪声子进程填满管道缓冲区导致死锁。
- **MCP Streamable HTTP SSE 缓冲挂死与测试超时截断**：`_StreamableHttpSession.request()` 对 `text/event-stream` 改为 `client.stream("POST", ...)` 边读边匹配 `request_id`，命中即返、不再等待流 EOF；`mcp/service.py::test_and_discover()` 不再把用户显式配置的较大 `timeout_seconds` 强行截断至 15 秒。
- **人工审批跨线程安全隐患**：`conversation/approvals.py::ApprovalManager` 补充线程锁与事件循环绑定，当同步 FastAPI 线程池中的 `POST /tasks/{id}/tool-approvals/{approval_id}` 调用 `resolve()` 时通过 `loop.call_soon_threadsafe()` 安全唤醒挂起中的 `asyncio.Event`。
- **工具参数 JSON 解析静默降级**：`conversation/chat_turn.py` 在模型返回非法 JSON 或非对象工具参数时，不再静默替换为 `{}` 执行工具或触发审批，改为返回显式 `invalid_tool_arguments` 工具错误让模型自我修正。

### Verification

- 后端 SQLite：`286 passed, 0 warnings`（从仓库根目录与 `backend/` 双目录运行均全绿，测试后 `backend/.test-artifacts/` 残留数为 0）。
- 后端 PostgreSQL：`62 passed, 0 skipped`（`mousehole_test` 实库运行）。
- 前端：`vue-tsc --noEmit` 0 错误、`vitest run` `118 passed`（13 个文件）、`vite build` 通过；`uvicorn` 启动与 `/api/v1/health` 返回 `0.8.1` 实测正常。
- 静态检查：`pyproject.toml` / `.github/workflows/ci.yml` 语法校验通过，全量 Python AST `E/F/B/ASYNC` 审计 0 告警（本机离线环境未安装 `ruff` 二进制，`ruff check` 待联网或首次 CI 实跑核验）。

## [0.8.0] - 2026-12-19

> Phase 10「外部连接能力（MCP Client）」：零依赖标准 MCP Client（Streamable HTTP / `stdio`）· 侧边栏「工具库」· 统一动态 `ToolRegistry` · 对话流人工审批卡片。

### Added

- **零新增依赖标准 MCP Client**（阶段归档 [archive/phase-10](archive/phase-10/README.md)、决策 [ADR-0020](adr/0020-mcp-client-and-tool-approval.md)）：基于现有 `httpx` 与标准库 `asyncio` 直接实现 MCP `2025-03-26` JSON-RPC 2.0 客户端（`backend/app/modules/mcp/`），覆盖 `initialize` / `notifications/initialized` / `tools/list` 分页 / `tools/call`，支持 Streamable HTTP（JSON 与 SSE 响应、`Mcp-Session-Id` 会话传递与关闭）及本地 `stdio` 子进程短连接。
- **MCP 管理接口与配置持久化**：新增 `GET /api/v1/mcp/presets`、`GET/POST /api/v1/mcp/servers`、`GET/PATCH/DELETE /api/v1/mcp/servers/{server_id}`、`POST /api/v1/mcp/servers/{server_id}/test` 与 `PATCH /api/v1/mcp/servers/{server_id}/tools/{tool_name}`；配置与凭证存本机 `data/mcp_config.json`（不入 Git，原子写，仅返回掩码，更新留空不覆盖原值，零数据库迁移），内置 5 个常用只读配置模板。
- **统一动态 ToolRegistry 与人工审批协调器**：新增 `conversation/tool_registry.py`（合并内置工具与外部 MCP 工具，安全编码为 ≤64 字符 `mcp__<server>__<tool>`，JSON Schema 归一化，超 `MCP_MAX_ACTIVE_TOOLS` 截断并显式记入 `degraded`）与 `conversation/approvals.py`（单进程 `asyncio.Event` 挂起/唤醒、跨 Task 校验 404、超时自动拒绝并清理、参数脱敏预览）；新增 `POST /api/v1/tasks/{task_id}/tool-approvals/{approval_id}`。
- **侧边栏「工具库（`/tools`）」与任务内审批交互**：侧边栏及 `Ctrl+K` 命令面板新增「工具库」（`ToolsView.vue` + `McpServerModal.vue`），支持模板快填、测试并发现、错误诊断、按策略筛选及三段式 **`直通 | 审批 | 禁用`** 开关；对话工作模式新增内嵌 `ToolApprovalCard.vue`（风险标签、脱敏参数、倒计时、批准/拒绝）及输入框轻量 `外部工具` 勾选弹层。

### Changed

- **消除工具提示硬编码**：`chat_prompts.py` 中的 `MODE_WORK_PROMPT` 与 `tools.py` 的 `tool_prompt(registry)` 改为从动态 `ToolRegistry` 生成工具清单；`chat_turn.py` 与 `messages.metadata.tools` 扩展 `source / server_name / display_name / approval` 轨迹留痕。
- **日志脱敏与运行参数**：`core/logging.py` 补充 `x-api-key`、`secret`、`token`、`password` 脱敏正则；`core/config.py`、`.env.example` 与 `docker-compose*.yml` 新增 `MCP_TOOL_TIMEOUT_SECONDS`、`MCP_CONNECT_TIMEOUT_SECONDS`、`MCP_APPROVAL_TIMEOUT_SECONDS`、`MCP_TOOL_RESULT_MAX_CHARS`、`MCP_MAX_ACTIVE_TOOLS`。
- **版本号统一升级至 `0.8.0`**：同步更新 `backend/app/main.py`、`frontend/package.json`、`SettingsView.vue` 与全套 living 文档。

### Verification

- 后端 SQLite `279 passed`（`pytest tests -q -m "not postgres"`，含真实 `stdio` 子进程与本地 Streamable HTTP/SSE 端到端测试；62 Postgres 用例未联库执行）/ 前端单测 `118 passed`（13 个文件，`vue-tsc` 0 错误、`vite build` 通过）。

## [0.7.0] - 2026-12-17

> Phase 9「内核体验与信任闭环」：Artifact 画布与 Diff · 引用原句置顶与直达表格/切片 · URL 网页导入 · 全链路 Markdown 中间层 · 全局默认模型。

### Added

- **Artifact 交互式画布与版本 Diff**（阶段归档 [archive/phase-9](archive/phase-9/README.md)）：新增 `POST /api/v1/artifact-series/{series_id}/versions`、`PUT /api/v1/artifact-series/{series_id}/current` 与 `POST /api/v1/artifacts/{artifact_id}/rewrite`；前端支持直接编辑正文追加新版本、选中片段局部改写、版本切换与 LCS 行级 Diff 对比（`frontend/src/utils/diff.ts`）。
- **引用原句置顶、原文表格高亮与跨页切片直达**：新增 `GET /api/v1/files/{file_id}/chunks/{chunk_id}`（返回 0-based `position`）；点击行内 `[S1]`/`[filename p.N]` 或底部 `来源` 芯片时，自动提取回答原句（`utils/citation.ts`）固定展示在文件预览切换栏上方；「文件内容」标签自动滚动并高亮命中的段落或表格行（`utils/documentLocator.ts`），点击「切片治理」自动计算分页 `offset` 居中直达对应切片，并将 Markdown/CSV 表格切片渲染为可读 HTML 表格。
- **小文档全量切片引用（`full_chunks`）**：当任务可用文件全部已索引但总切片数 `< rag_min_chunks`（默认 20）时，按原文 `chunk_index` 顺序全量注入带 `[S1]..[Sk]` 编号的切片，兼顾小文档全文无损与引用核验。
- **URL 网页抓取入库**：新增 `POST /api/v1/files/import-url` 与前端 `UrlImportModal.vue`，抓取公网网页正文转 Markdown 存入资料库或绑定当前任务（内置 `http/https` 校验与 SSRF 私网/回环地址防护）。
- **全局默认模型配置接口**：新增 `GET/PUT /api/v1/models/default`（持久化于 `data/provider_config.json`），在设置页显式区分并配置工作空间默认对话模型。

### Changed

- **Markdown 中间层全面落地**：PyMuPDF 原生 PDF 矢量表格通过 `find_tables()` 转为标准 Markdown 管道表并去重表格区文本块（`pdf_markdown.py`）；CSV 通过 `parse_csv_to_markdown` 转 Markdown 表格；VLM OCR Prompt 明确输出 Markdown 表格；前端 PDF「文字」视图同步支持 Markdown 表格渲染与页标题定位。
- **PDF 纯扫描页无字兜底路由**：`inspect_pdf` 在 `image_coverage >= 70%` 基础上补充 `text_chars < 30 and image_coverage >= 15%` 判定为 OCR 页，覆盖半页扫描与大留白扫描件。
- **侧边栏与工作台视口稳定性**：精简侧边栏（移除冗余「最近任务」、优化字号与留白）；锁死 `TaskView` 与 `UiSplitPane` 视口高度，确保对话输入框固定在底部，长成果或长对话不再撑走输入区。
- **模型过滤与默认上限**：模型列表自动过滤 `bge-m3`、`vl` 等非对话（embedding / rerank / vision-only）模型；Provider 列表移除冗余默认标识；`DEFAULT_MAX_TOKENS` 提升至 `8192`。

### Fixed

- 修复 `structure_chunker.py` 将独立 Markdown 引用块输出为 `block_type = "blockquote"` 时违反 `file_chunks` CHECK 约束导致索引失败的问题，在落库前统一归一化至 `paragraph`。
- 修复 DeepSeek 思考模式下因 `max_tokens` 偏小或工具链耗尽导致空正文并报「本次对话失败」的问题，以及前端 `ModelControls.vue` 未同步最新 `DEFAULT_MAX_TOKENS` 默认值标签的问题。
- 修复跨页切片引用点击进入「切片治理」时仅高光而未自动切页滚动定位到目标切片的问题，以及 Markdown 表格内转义竖线 `\|` 与 `<br>` 换行的渲染问题。

### Verification

- 后端 SQLite `265 passed`（`pytest tests -q -m "not postgres"`；62 Postgres 用例待联库验证）/ 前端单测 `115 passed`（13 个文件，`vue-tsc` + `vite build` 通过）/ Playwright E2E `3 passed` 并完成表格/引用定位浏览器实测。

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
| v0.7.0 | 2026-12-17 | `6d7dd0b` |
| v0.8.0 | 2026-12-19 | `3f9f229` |
| v0.8.1 | 2026-12-20 | `9993852` |
| v0.8.2 | 2026-12-20 | `e3ebfba` |
