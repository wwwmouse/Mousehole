# Phase 9 归档：v0.7.0「内核体验与信任闭环」

> **状态：** 已交付（2026-12-17），冻结，只读。  
> **上游：** 阶段总览与后续计划见 [`docs/ROADMAP.md`](../../ROADMAP.md)；版本变更见 [`docs/CHANGELOG.md`](../../CHANGELOG.md)。

## 1. 要解决的问题

1. **成果难以直接迭代修改**：Artifact 长期停留在只读预览和「重新生成」，缺乏直接编辑并追加版本、选中段落让 AI 局部改写，以及直观查看相邻版本行级差异的画布体验。
2. **引用溯源与表格阅读割裂**：点击引用后缺少“AI 回答原句”与原文的并列对照；长文档与 `.xlsx`/`.csv`/原生 PDF 表格在预览及切片面板里以原始纯文本堆叠难读；已索引但切片数 `< 20` 的小文档因未进 RAG 链路导致完全无引用可用；部分引用跨越切片分页时仅高光而未自动定位到对应页码。
3. **缺少网页资料入口**：用户需要一个轻量、可核对的公网网页抓取入口，将技术文档与参考资料直接转为 Markdown 纳入资料库或任务上下文。
4. **模型治理与工作台细节痛点**：Workspace 全局默认模型长期缺乏显式设置入口，模型下拉混入 `bge-m3` 等非对话模型；DeepSeek 思考模式下工具或 token 耗尽偶发空正文失败；三栏工作台在长成果/长对话场景下输入区被撑走；独立 Markdown 引用块（`blockquote`）在分块入库时触发 PostgreSQL CHECK 约束失败；纯扫描且留白较大的 PDF 页易被 70% 单一阈值漏判。

## 2. 采用的手段

### 2.1 Artifact 交互式画布与版本 Diff
- 新增后端接口：`POST /api/v1/artifact-series/{series_id}/versions`、`PATCH /api/v1/artifact-series/{series_id}/current`、`POST /api/v1/artifacts/{artifact_id}/rewrite`。
- 重构 `TaskArtifacts.vue` 与 `utils/diff.ts`：支持直接编辑正文保存为新版本、选中文本片段调用模型局部改写、按版本切换 `current` 指针，以及任意相邻版本间的 LCS 行级 Diff 对比（Zen 模式同样支持）。

### 2.2 引用信任闭环与全链路 Markdown 化
- **置顶回答原句 + 双切直达**：点击聊天消息中的 `[S1]` / `[filename p.N]` 行内引用或底部 `来源` 芯片，提取所在回答句子（`utils/citation.ts`）固定展示于预览弹窗顶部切换栏上方；「文件内容」标签自动高亮对应段落/表格行并内部平滑滚动（`utils/documentLocator.ts`）；点击「切片治理」标签基于 `GET /api/v1/files/{file_id}/chunks/{chunk_id}` 返回的 0-based `position` 自动切页并居中滚动到目标切片。
- **小文档全量切片引用（`full_chunks`）**：当任务资料全部已索引但总切片数 `< rag_min_chunks`（默认 20）时，按原文顺序全量注入带 `[S1]..[Sk]` 编号的切片，兼顾 100% 全文无损与精准引用。
- **Markdown 中间层统一与可读表格**：补齐 PyMuPDF `find_tables()` 原生 PDF 矢量表格转 Markdown 管道表（`document/pdf_markdown.py`）、CSV 转 Markdown 表格（`parse_csv_to_markdown`）、VLM OCR 要求输出 Markdown 表格；前端「文件内容」与 `FileChunksPanel` 将表格切片与文档渲染为真正的 HTML 表格，PDF「文字」视图同步走 `MarkdownText` 渲染与页码兜底定位。
- **约束修复与纯扫描页无字兜底**：`structure_chunker.py` 在落库前将 `blockquote` 等非持久化块类型归一化为 `paragraph`；`pdf_router.py` 新增 `text_chars < 30 and image_coverage >= 15%` 扫描页无字兜底规则（保留原 `>= 70%` 阈值不变）。

### 2.3 URL 网页抓取入库
- 新增 `POST /api/v1/files/import-url`（`file/url_importer.py`）与 `UrlImportModal.vue`：校验 `http/https` 与 SSRF 私网/回环地址防护，通过 `lxml.html` 提取网页正文转成干净 Markdown 存入资料库，并支持直接绑定项目或当前任务。

### 2.4 模型治理与工作台稳定性收口
- 新增 `GET/PUT /api/v1/models/default`（持久化于 `data/provider_config.json`），在 `SettingsView.vue` 显式配置全局默认模型并过滤非对话模型（`embed`/`rerank`/`vl` 等）；`DEFAULT_MAX_TOKENS` 提升至 `8192` 并同步修复 `ModelControls.vue` 与 DeepSeek 思考模式空正文降级重试。
- 优化 `AppShell.vue`（移除侧边栏冗余 `最近任务`，调整字号与留白）及 `TaskView.vue` / `UiSplitPane.vue` 视口高度锁死，确保聊天输入框始终固定在底部不随长成果或长消息流漂移。

## 3. 交付记录与参考提交

| 批次 | 内容 | 提交 |
|---|---|---|
| 后端模型与对话修复 | 全局默认模型配置、过滤非对话模型、DeepSeek 思考模式恢复与 `DEFAULT_MAX_TOKENS = 8192` | `8ed452b` |
| 后端 v0.7.0 接口 | Artifact 画布编辑/改写/切换、单切片位置查询与 URL 网页抓取入库接口 | `6af02ef` |
| 前端布局与模型面板 | 侧边栏优化、TaskView 视口锁死、全局默认模型设置与 `ModelControls` 参数修复 | `776ce5a` |
| 前端 v0.7.0 核心功能 | Artifact 画布与 LCS Diff、行内引用与跨页切片跳转定位、URL 网页导入弹窗 | `746e7f4` |
| 后端引用与文档中间层 | 小文档全量切片引用、PDF 矢量表格/CSV/OCR Markdown 化、纯扫描页无字兜底与 `blockquote` 修复 | `05b84a2` |
| 前端原句置顶与表格高亮 | 引用预览置顶回答原句、表格渲染与行级滚动高亮、直达切片治理及 PDF 文字视图 Markdown 化 | `6d7dd0b` |

## 4. 验收结果

- **后端测试**：SQLite `pytest tests -q -m "not postgres"` **265 passed**（含 `test_default_model.py`、`test_artifacts_canvas.py`、`test_citation_lookup.py`、`test_url_import.py`、`test_chat_context.py`、`test_pdf_ocr.py`、`test_structure_chunker.py` 等新增回归用例）。
- **前端构建与单测**：`vue-tsc --noEmit` 0 错误、`vitest run` **115 passed**（13 个测试文件，含 `diff.spec.ts`、`citation.spec.ts`、`documentLocator.spec.ts`、`markdown.spec.ts`）、`vite build` 通过。
- **E2E 与浏览器实测**：Playwright `core-flow` 核心闭环 `3 passed`，并在无头 Edge 中完成对 `.xlsx`/`.csv`/长 `.md` 文件的引用原句置顶、表格行级高亮、跨页切片 `offset=50` 直达跳转及浅/暗双主题实测。

## 5. 非目标

- 数据库表结构变更与 Alembic 迁移（表结构沿用 `u1v2w3x4y5z6`）。
- 外部 MCP Client 连接与外部工具白名单治理（归入 Phase 10 / `v0.8.0`）。
- 前端手动「强制整页 OCR」开关及复杂 PDF 多栏/公式版面检测模型。
