# ARCHITECTURE.md — mousehole 系统架构

**文档版本：** v1.0.0（正式版发布：安全并发硬化、整项目便携导出与内置 Skill 升级）
**状态：** living（长期维护）  
**最后更新：** 2027-01-01
**定位：** 当前系统的整体结构、仓库职责、四层技术边界与模块衔接方式。字段级细节以代码与迁移为准。  
**相关文档：** `ROADMAP.md`（阶段规划）、`DATA_MODEL.md`（数据不变量）、`adr/`（决策记录）、`CHANGELOG.md`（版本变更）、`AGENTS.md`（工程约束）。

---

## 1. 系统定位与不变量

mousehole 是面向个人用户的轻量 **Local-first 资料查询与文档交付工作台**，采用**模块化单体**：单用户、本地部署优先，前端只通过 REST + SSE 访问后端；明确不做重型可视化 DAG 拖拽编排器，不做自主改写本地代码库的 Coding Agent 闭环，也不再建设面向第三方二次开发的重型场景包 Manifest / 插件式渲染注册表框架（见 [ADR-0022](adr/0022-personal-workspace-focus-and-single-track-chat.md)）。

任何阶段都不能破坏的不变量：

1. **分层方向**：`api → service → repository → infrastructure`；模块之间优先走公开 Service，Infrastructure 不得反向依赖业务。
2. **后台任务状态唯一来源**：OCR 与知识库索引任务（`OcrJob` / `IndexJob`）的状态与租约只能由对应后端 Service / `rag/queue.py` 流转，前端只读。
3. **工具受控**：模型只能调用统一 `ToolRegistry` allowlist（内置受控工具 + 用户启用的外部 MCP 工具）内的工具；无 Shell、无任意文件系统、无未经人工确认的外部写。
4. **成果独立**：Artifact 不依赖 Conversation 存在；新版本不覆盖历史；来源可追溯（可空 `citations` 引用快照）。
5. **上下文显式**：可用上下文 ≠ 实际输入；必须按预算构建，禁止无预算拼接全文。
6. **失败显式**：解析、模型、保存失败必须显式失败并留痕；取消 ≠ 失败。

**已落地的扩展缝：**

- **外部连接缝（v0.8.0，已实现）**：基于 `httpx` + `asyncio` 的零依赖标准 MCP（`2025-03-26`）Client（`stdio` / Streamable HTTP），动态工具纳入统一 `ToolRegistry` 白名单；仅本机非开放网络（`openWorldHint != true`）的显式只读且非破坏性工具默认直通，开放网络、远程 HTTP 连接器、写操作与未标注工具默认走对话流内嵌人工审批卡片（`ApprovalManager`）。

**冻结的非目标扩展框架（ADR-0022）：**

- 已放弃面向第三方二次开发的重型 Manifest 场景包与插件式 `ArtifactRendererRegistry`，保持轻量个人工作台内核。

**单一事实源：** 表结构以 `backend/app/modules/*/models.py` + `backend/alembic/versions/` 为准；API 以 FastAPI 路由/OpenAPI 为准；界面以 `frontend/src` 为准。

---

## 2. 整体架构

### 2.1 运行时拓扑

```text
浏览器（Vue 3 SPA）
   │  REST + SSE（/api/v1）
   ▼
Nginx（生产） / Vite dev server（开发）
   │  反向代理
   ▼
FastAPI（backend/app/api/v1）
   │
   ├── Service 层（业务规则/事务）
   │      ├── Repository → SQLAlchemy → PostgreSQL
   │      ├── File/Storage → storage/（内容寻址）
   │      └── Model Adapter → OpenAI 兼容（含自定义模板）/ DeepSeek / Ollama
   │
   ├── OCR 任务线程（进程内）
   │      ├── PyMuPDF：PDF 页路由与渲染
   │      └── 视觉模型 OCR：支持通过 `data/runtime_services.json` 热配置本地 Ollama 或 OpenAI 兼容视觉 API
   │
   └── 知识库 worker（进程内，v0.5.0）
          ├── PostgreSQL 队列（FOR UPDATE SKIP LOCKED）
          └── Embedding：支持通过 `data/runtime_services.json` 热配置本地 Ollama 或标准 OpenAI `/v1/embeddings`
```

### 2.2 部署形态

- **生产**：`docker compose` 启动 frontend（Nginx）、backend、PostgreSQL。
- **开发**：`docker-compose.dev.yml` 启动 Vite dev server、FastAPI reload、PostgreSQL。
- **本地数据**：`data/`（`provider_config.json`、`mcp_config.json`、`runtime_services.json` 等配置）、`storage/`（文件字节）、PostgreSQL 数据卷。
- **模型**：DeepSeek / OpenAI / 自定义 OpenAI 兼容服务走外网或本地网关；也支持全云端 Embedding 与视觉 OCR 配置（无需宿主机常驻 Ollama）。若使用宿主机 Ollama，容器通过 `host.docker.internal` 访问。
- **单实例假设**：进程内 OCR 任务线程与知识库 worker；不做多副本调度。

---

## 3. 仓库地图

### 3.1 顶层结构

```text
mousehole/
├── backend/                 FastAPI 后端
│   ├── app/
│   │   ├── api/v1/           HTTP/SSE 路由
│   │   ├── modules/          业务能力模块
│   │   ├── core/             配置、日志
│   │   ├── shared/           异常、枚举、usage、DB 类型
│   │   └── infrastructure/   SQLAlchemy Base/Session/模型注册
│   ├── alembic/              数据库迁移
│   └── tests/                pytest
├── frontend/                Vue 3 前端
│   ├── src/api/             HTTP/SSE 客户端与 DTO
│   ├── src/components/      核心页面组件
│   ├── src/views/           页面
│   ├── src/composables/     Chat 流式状态
│   ├── src/stores/          Pinia 跨页状态
│   ├── src/router/          路由
│   ├── src/utils/           SSE、格式化、文件类型
│   └── src/styles/          设计 token 与全局 CSS
├── scripts/                 备份/恢复、版本校验、RAG 评测与基准脚本
├── docs/                    ROADMAP / ARCHITECTURE / DATA_MODEL
├── data/                    Provider / MCP / 运行时服务配置等本地数据（不入 Git）
├── storage/                 文件内容寻址存储（不入 Git）
├── VERSION                  应用版本号单一事实源
├── docker-compose*.yml
├── .env.example
├── README.md
└── AGENTS.md
```

### 3.2 前端核心模块

```text
frontend/src/
├── api/            HTTP/SSE 客户端与 OpenAPI 类型契约（client/chat/endpoints/types/openapi.json/openapi.generated.ts/contract.check.ts）
├── composables/    useChatStream.ts / useFilePreview.ts / useTaskWorkspace.ts
├── components/     AppShell / CommandPalette / ActivityCenter / AmbientBackground / Modal（reka-ui Dialog）；
│                   ui/{UiButton, UiBadge, UiTabs, UiField, UiEmpty, UiTable, UiSplitPane, UiSelect, UiTooltip, UiPopover, UiSkeleton}；
│                   task/{TaskSourcesPane, TaskInspectorPane}；
│                   settings/{ProviderSettingsSection, RuntimeServicesSection, DiagnosticsSection}；
│                   library/LibrarySearchPanel；
│                   ChatPanel + chat/{ChatComposer, ChatMessageList, ToolApprovalCard}；
│                   TaskArtifacts + artifacts/{ArtifactReaderEditor, ArtifactDiffPanel, ArtifactRewriteModal}；
│                   FilePreviewModal + files/FileContentPane + file-preview/{FileIndexCard, FileChunksPanel}；
│                   tools/{McpServerCardList, McpToolPolicyTable} / mcp/McpServerModal / UrlImportModal
├── directives/     reveal.ts / stagger.ts
├── views/          HomeView / TasksView / ProjectsView / ProjectDetailView / TaskView /
│                   LibraryView / ArtifactsView / SkillsView / ToolsView / SettingsView / NotFoundView
├── stores/         app.ts（工作空间/主题/命令面板/通知）、knowledge.ts（后台知识库任务轮询）
├── styles/         main.css（Atelier 浅/暗双主题设计令牌、reka-ui 浮层/骨架样式、@media print 打印样式）
└── utils/          sse.ts / markdown.ts / markdownMath.ts / diff.ts / citation.ts / documentLocator.ts /
                    ui.ts / format.ts / taskFiles.ts / taskNav.ts
```

### 3.3 后端 API 核心路由

```text
backend/app/api/v1/
├── chat.py          Chat HTTP/SSE 与外部工具人工审批（POST /tasks/{id}/tool-approvals/{approval_id}）
├── mcp.py           MCP 外部连接器 CRUD / 预设 / 测试发现 / 逐工具策略
├── ocr.py           OCR / 页文本
├── files.py         文件 / Library / URL 网页抓取入库（POST /files/import-url）
├── settings.py      Embedding / OCR 运行时热配置（GET/PUT /settings/services）
├── tasks.py         Task CRUD
├── task_files.py    Task 可用文件
├── projects.py      Project / 项目文件 / 整项目便携导出（GET /projects/{id}/export）
├── artifacts.py     成果系列/版本/消息转存（from-message）/画布改写与切换/导出（DOCX/MD）/全局只读索引（GET /api/v1/artifacts）
├── rag.py           知识库任务 / 全局资料库快查（POST /rag/search）/ 切片治理 / 单切片位置查询（GET /files/{id}/chunks/{chunk_id}）
└── supporting       workspaces / skills / providers（含自定义 CRUD）/ models（含 default）/ stats / health（含 /health/diagnostics）
```

### 3.4 后端 modules 核心模块

```text
backend/app/modules/
├── conversation/    Chat 主干（chat_turn/chat_context/chat_prompts/citations/tools/tool_registry/approvals）
├── mcp/             外部连接器与零依赖 MCP Client（config/client/presets/service/schemas）
├── context/         Task 可用文件与预算（service/builder）
├── document/        PDF/Word/Excel/CSV 解析（service/parsers/parsers_office/pdf_markdown/pdf_router/ocr_service/vlm_ocr）
├── ocr/             页文本与页面准备任务（service）
├── file/            文件、内容寻址存储与网页入库（service/storage/url_importer）
├── model/           Provider、默认模型、运行时服务热配置与适配器（service/config/runtime_services/adapters）
├── rag/             知识库流水线（markdown_blocks/structure_chunker/queue/worker/
│                    service/chunk_service/embeddings/query/retriever/reranker/context）
├── artifact/        成果系列/版本/局部改写与 DOCX 导出（service/docx_exporter）
└── supporting       task / project（含 exporter.py 整项目 .zip 导出）/ skill / workspace / stats
```

> 应用版本号由 `backend/app/core/version.py` 统一读取根级 `VERSION` 文件。只给核心模块加注释；内部文件不逐行解释。`models.py` / `repository.py` / `schemas.py` 分别负责表结构、数据库查询、API DTO，跨模块优先调用 `service.py`。

---

## 4. 四层架构

### 4.1 前端层（Vue 3 SPA）

| 模块 | 技术 | 用途 |
|---|---|---|
| 页面与组件 | Vue 3.5 + TypeScript + `reka-ui` | 页面、消息、文件预览、无障碍无头原语（下拉/气泡/浮层） |
| 构建与开发 | Vite 6 | 开发服务器与生产构建（vendor chunk 分离） |
| 路由 | Vue Router 4 | 页面导航 |
| 跨页状态 | Pinia 2 | 用户偏好、共享状态 |
| 类型契约 | `openapi-typescript` | 由 `scripts/export_openapi.py` 导出 Schema 并做编译期 DTO 校验 |
| Markdown 渲染 | `markdown-it` + `katex` + `highlight.js`（按需） | 出版级公式/语法高亮/脚注/任务清单渲染，强制 `html: false` |
| HTTP / SSE | 原生 `fetch` + 自定义 SSE 解析 | Chat、OCR/RAG 进度 |
| 样式 | 原生 CSS 变量 | 浅/暗双主题（Alabaster Studio / Obsidian Slate）、双动效语域、桌面优先 |
| 字体与图标 | `@fontsource` + `lucide-vue-next` | 自托管展示衬线/正文/技术等宽字体与统一线性图标 |
| 测试 | Vitest 5 + Playwright | 单元测试、Mock E2E 与真实后端全栈冒烟 E2E |

```text
浏览器
  ↓
页面 / 组件（Vue）
  ↓
Vue Router
  ↓
HTTP / SSE 客户端
  ↓
/api/v1
  ↑ JSON / SSE
页面状态（Pinia + 局部状态）
  ↓
Markdown / Citation / 进度渲染
```

### 4.2 后端层（FastAPI + 模块化单体）

| 模块 | 技术 | 用途 |
|---|---|---|
| 运行时 | Python 3.14 | 应用进程 |
| HTTP / SSE | FastAPI + Uvicorn | REST、流式响应 |
| DTO / 校验 | Pydantic v2 | 请求/响应模型 |
| ORM | SQLAlchemy 2.x（同步） | 数据访问 |
| 迁移 | Alembic | 表结构版本 |
| 数据库驱动 | pg8000 | PostgreSQL 连接 |
| 外部调用 | httpx | Provider、Ollama、VLM |
| PDF 处理 | PyMuPDF + pypdf | 页文本、原生矢量表格提取（`find_tables`）、页图渲染 |
| Office 与网页 | python-docx + openpyxl + lxml | Word/Excel/网页正文 → Markdown；Markdown → DOCX 零新增依赖导出 |
| RAG | 结构分片 + Ollama / OpenAI 双协议 embedding | 分片、embedding、混合召回与全局快查 |
| 后台任务 | asyncio worker + ThreadPoolExecutor | 索引队列、OCR 任务、失联回收 |
| 测试 | pytest + TestClient | 单元与 API 集成测试 |

```text
HTTP / SSE
  ↓
api/v1：路由、参数校验、错误映射
  ↓
modules/*/service：业务规则、事务、状态机
  ↓
modules/*/repository：查询与持久化
  ↓
SQLAlchemy / infrastructure
  ↓
PostgreSQL

旁路：
  File service ──→ storage/ 内容寻址文件
  Provider / Ollama ──→ 模型与 embedding
```

### 4.3 API 层（REST + SSE）

| 模块 | 技术 | 用途 |
|---|---|---|
| 普通接口 | REST + JSON | CRUD、查询、任务状态 |
| 流式接口 | SSE（`text/event-stream`） | Chat 流式输出与工具审批 |
| DTO | Pydantic v2 | 请求/响应契约 |
| 错误 | 统一错误 envelope | code / message / details |
| 请求追踪 | Request ID | 日志关联 |

```text
前端
  ↓
/api/v1
  ├─ Workspace / Project / Task
  ├─ File / OCR / RAG（含全局快查）
  ├─ Chat（含工具审批）
  ├─ Artifact（含引用快照 / DOCX 导出）/ Skill
  └─ Provider / Settings / Model / Stats / Health（含一键诊断）
  ↓
Service 层
  ↓
JSON / SSE 返回
```

### 4.4 数据库与存储层

| 模块 | 技术 | 用途 |
|---|---|---|
| 数据库 | PostgreSQL 16 | 业务数据与派生数据 |
| ORM | SQLAlchemy 2.x | Session、模型、事务 |
| 迁移 | Alembic | upgrade / downgrade |
| 主键与时间 | UUID v4 / UTC | 稳定标识与时间 |
| 文件字节 | 内容寻址存储 | `storage/objects/...` |
| Provider 配置 | JSON + `.env` | 运行时配置 |

```text
FastAPI / Service
  ↓
Repository / SQLAlchemy
  ↓
PostgreSQL
  ├─ Workspace / Project / Task / File
  ├─ Conversation / Message
  ├─ Artifact / Skill
  ├─ file_pages / ocr_jobs
  └─ file_chunks / chunk_embeddings / index_jobs（队列 + 阶段 + 页级进度）

File service ──→ storage/objects：原始文件字节
Config ────────→ .env / data/provider_config.json / data/runtime_services.json / data/mcp_config.json
```

---

## 5. 核心链路

### 5.1 整体链路

#### 5.1.1 整体链路

```text
前端：ChatPanel.vue / TaskView.vue / FilePreviewModal.vue / LibraryView.vue / ProjectDetailView.vue
  ↓
后端适配层：chat.py / artifacts.py / files.py / rag.py
  ↓
文件：file/service.py::upload_file → storage（内容寻址）→ File 行
页面准备：ocr/service.py::run_job → document/pdf_router.py::inspect_pdf → file_pages
知识库：rag/service.py::run_job → structure_chunker.py::split_markdown → file_chunks / chunk_embeddings
Chat：conversation/chat_turn.py::prepare_chat_turn → 上下文 → model/service.py::stream_chat（工作模式支持按 Skill 一键发送与 save_artifact）
全局快查：rag.py::search_library → 混合召回 / 词法降级 → 命中切片与页码
结果：Message + citations / Artifact（含 citations 快照，支持 DOCX / Markdown 导出）
```

工作模式 Chat（含按 Skill 一键发送）是唯一生成链路，既产流式消息，也可通过 `save_artifact` 工具或助手消息「存为成果」按钮沉淀独立版本化 Artifact；免建 Task 的日常查找走全局资料库快查（`POST /api/v1/rag/search`）。

#### 5.1.2 核心数据落点

| 数据 | 作用 | 是否派生 |
|---|---|---|
| `files` | 用户上传的原始文件，内容寻址存储 | 否，事实源 |
| `file_pages` | PDF 页文本（文本层或 OCR） | 是，可重建 |
| `file_chunks` / `chunk_embeddings` | 检索切片与向量 | 是，可重建 |
| `messages` | 对话消息与引用元数据 | 否，对话结果 |
| `artifacts` | 带引用快照的版本化成果（支持 DOCX / Markdown 导出） | 否，成果事实源 |

### 5.2 功能模块

#### 5.2.1 Chat：一条消息如何被组织

**图 1：Chat 一条消息**

```mermaid
%%{init: {"flowchart": {"useMaxWidth": false}}}%%
flowchart TD
    A["ChatPanel.vue<br/>输入、流式消息展示"] --> B["chat.py::send_message<br/>接收请求、返回 SSE"]
    B --> C["conversation/chat_turn.py::prepare_chat_turn<br/>收集上下文、构建调用计划"]
    C --> QRY["rag/query.py::build_retrieval_queries<br/>追问改写、多专业 query"]
    QRY --> D{"conversation/chat_context.py::_try_rag_context<br/>判断是否走 RAG"}
    D -->|是| E["rag/retriever.py::retrieve_many<br/>向量 + 词法 RRF 候选召回 top20"]
    E --> F["rag/reranker.py::rerank<br/>相关性重排 top12"]
    F --> G["rag/context.py::build_chat_context<br/>邻页扩展、组装 [S1]"]
    D -->|否| H{"conversation/chat_context.py::_read_text<br/>有页文本?"}
    H -->|是| I["ocr/service.py::get_pages_text<br/>读取页级文本"]
    H -->|否| J{"conversation/chat_context.py::_render_context<br/>原文件 > 10MB?"}
    J -->|是| K["标记 skipped<br/>提示 read_task_file"]
    J -->|否| L["document/service.py::extract_text<br/>解析原文"]
    G --> M["conversation/chat_prompts.py::build_messages<br/>系统提示 + 历史"]
    I --> M
    L --> M
    K --> M
    M --> N{"mode == work?"}
    N -->|chat| O["model/service.py::stream_chat<br/>单次流式生成回答"]
    N -->|work| P["model/service.py::stream_chat<br/>单循环流式（含 tools，最多 4 轮）"]
    P -->|tool_call_delta| T["ToolRegistry 执行 / 人工审批<br/>回填 tool 结果"]
    T --> P
    P -->|预算耗尽| EXH["追加收口 system 提示<br/>tools=None 终答"]
    P -->|无工具调用| CIT["conversation/citations.py::extract_citations<br/>提取并校验 [S#]"]
    EXH --> CIT
    O --> CIT
    CIT --> R["conversation/service.py::append_message<br/>保存消息 + SSE"]
```

- 对话模式无工具；工作模式工具由模型决定，且输入框支持选中 Skill 后一键切换工作模式发送；模型调用 `save_artifact` 或用户点击助手消息「存为成果」时，自动把本轮服务端已校验的 `citations` 快照一并写入 `artifacts.citations`。
- 历史只取 `context_start_sequence` 之后、最近 `CHAT_HISTORY_LIMIT` 条，并叠加基于剩余上下文窗口的 Token 软预算裁剪（始终至少保留最近 2 条消息）。
- 工具失败显式回传，不伪装成功。
- 自动文件上下文与工具读取是两条路径：前者由 `conversation/chat_context.py` 处理，后者由模型主动调用 `read_task_file`。
- 长文档优先 RAG（已索引块 ≥ `rag_min_chunks`）；若同轮还混用了尚未建切片的临时附件、Skill 资料或未索引文件，系统在剩余预算内按 `temporary → skill_asset → 其他未索引文件` 优先级续编 `[S#]` 补充注入上下文，对超大/解析失败/超预算文件显式提示降级，绝不静默丢弃；全部已索引但切片数较少的小文档按原文顺序注入全量 `[S#]` 切片（`full_chunks`）；含未索引文件且未触发 RAG 时回退全文。
- RAG 与全量切片路径只允许引用本轮片段编号 `[S#]`，全文路径兼容 `[文件名 p.N]`；服务端校验后才写入 `metadata.citations`。
- 前端点击引用时提取对应回答原句固定展示于预览顶部，在「文件内容」自动高亮目标段落或表格行并内部平滑滚动；切至「切片治理」则按切片 `position` 跨页直达。
- `citation_status` 为 `missing/partial` 时前端显示“未找到可核验引用/部分引用无法核验”，不把无依据回答伪装成有来源。

#### 5.2.2 文件与页面准备

**图 2：PDF 页面准备**

```mermaid
%%{init: {"flowchart": {"useMaxWidth": false}}}%%
flowchart TD
    A["rag/service.py::_collect_pages<br/>PDF 缺页文本时调用 prepare_file"] --> B["ocr/service.py::prepare_file<br/>等待/复用已有任务，否则创建"]
    B --> C["ocr/service.py::run_job<br/>索引 worker 内同步执行页面准备"]
    C --> D["document/pdf_router.py::inspect_pdf<br/>逐页计算图片覆盖率"]
    D --> E{"coverage >= 70 或<br/>(文字 < 30 且 coverage >= 15)?"}
    E -->|是| F["document/vlm_ocr.py::VlmOcrClient.recognize_page<br/>Qwen3-VL 识别页图并输出 Markdown"]
    E -->|否| G["document/pdf_markdown.py::extract_page_markdown<br/>PyMuPDF 提取文本层与矢量表格"]
    F --> H["file_pages 表<br/>写入页文本"]
    G --> H
    H --> I["ocr/service.py::run_job<br/>完成任务、记录失败页"]
    I --> J["rag/service.py::invalidate_file<br/>标记旧任务失效；活动索引任务不删分片"]
    H --> K["rag/service.py::_write_page_progress<br/>页级进度镜像回索引任务"]
```

- 文件只存一份：`file/service.py::upload_file` 负责哈希与内容寻址；Library、项目私有、Task 临时文件共用 `files` 表，通过 `ProjectFile` / `TaskFileOverride` 区分作用域。
- 项目私有文件通过 `is_temporary` + `owner_project_id` 标识，不进入 Library；Task 临时文件在轮次结束后清理。
- PDF 按页判断文本层或 OCR：图片覆盖率 ≥ 70% 或无文字层半页扫描（`text_chars < 30` 且覆盖率 ≥ 15%）走 VLM OCR 并输出 Markdown；其余走 PyMuPDF 提取文本层与矢量表格，页文本写入 `file_pages`。Word/Excel/CSV/Markdown 由 `document/service.py::extract_text` 统一转为 Markdown 中间表示；公网网页经 `file/url_importer.py` 做 SSRF 校验并提取正文转 Markdown 入库。
- 页文本是派生数据，原文件仍是唯一事实源；重新页面准备会让旧 RAG 索引失效。
- 前端只有一个「开始索引」入口：索引任务在缺页文本时自动编排页面准备（OCR/文本层）。`POST /files/{id}/ocr` 仅保留为兼容/测试入口；索引进行中会返回 409。`prepare_file` 发现已有 OCR 任务时会等待并复用，不再并发创建第二个任务。

#### 5.2.3 知识库：索引与召回

**图 3：RAG 索引与召回**

```mermaid
%%{init: {"flowchart": {"useMaxWidth": false}}}%%
flowchart TD
    subgraph INDEX["索引侧"]
        A["FilePreviewModal.vue::startIndex<br/>发起索引并轮询"] --> B["rag.py::start_index<br/>创建索引任务"]
        B --> C["rag/service.py::start_job<br/>queue.enqueue(pending)"]
        C --> D["rag/worker.py::_claim<br/>queue.claim（SKIP LOCKED）"]
        D --> E["rag/service.py::run_job<br/>_run_stages"]
        E --> P{"PDF 页文本缺失?"}
        P -->|是| Q["ocr/service.py::prepare_file<br/>复用/等待 OCR 任务，或创建并同步执行"]
        P -->|否| F["rag/markdown_blocks.py::parse_markdown_pages<br/>结构块 + heading_path"]
        Q --> F
        F --> G["rag/structure_chunker.py::split_markdown<br/>结构优先 + 递归兜底"]
        G --> H["rag/repository.py::add_chunk<br/>file_chunks"]
        H --> I["rag/embeddings.py::embed_texts<br/>chunk_embeddings"]
        I --> J["rag/queue.py::complete<br/>index_jobs done"]
        J --> K["useFilePreview.ts::startIndexPolling<br/>轮询 GET /files/{id}/index"]
    end

    subgraph QUERY["提问侧"]
        U["用户问题"] --> R["rag/retriever.py::retrieve_many<br/>向量 + 词法 RRF 候选召回 top20"]
        R --> S["rag/reranker.py::rerank<br/>相关性重排 top12"]
        S --> T["rag/context.py::build_chat_context<br/>邻页扩展、[S1] 上下文"]
    end

    I -.-> R
    M["rag/chunk_service.py::update_chunk / create_qa_chunk<br/>人工编辑 / QA 补丁"] -.-> H
    T --> V["Chat 生成 + Citation<br/>模型回答并返回来源"]
```

v0.5.0 起，索引任务由 `rag/worker.py::_claim` 通过 `rag/queue.py::claim` 领取；分块实际走 `structure_chunker.py::split_markdown`（`chunker.py::split_pages` 仅保留兼容入口），先按 `markdown_blocks.py::parse_markdown_pages` 的标题/段落/表格切块，再对超长段落递归兜底。

- 目标 800 字、最小 200 字、原子硬上限 4000 字、兜底重叠 80 字；真实表格/代码/公式不内部截断，PDF 表格页按行切到 900 字。
- 任务状态 `pending → running → completed / failed / cancelled`，阶段 `queued → prepare_pages → normalize → chunk → embed → done`；PostgreSQL 用 `FOR UPDATE SKIP LOCKED` 领取。
- 重索引只重建自动切片（`chunk_kind=auto && !is_manual`）；人工切片与 QA 补丁保留，编辑切片由 `chunk_service.py` 先重嵌入再落库。
- 召回为混合检索：向量（bge-m3 余弦，采用 Python C 层 `math.sumprod` 与模长预计算）与独立词法通道（`_CompiledLexicalQuery` 预编译精确字母数字 token + 中文 bigram）各自排序，多子查询向量权重按 `1/M` 归一后与词法通道经 RRF（k 默认 60，可由 `RAG_RRF_K` 调整）融合取 top20 并透传 `rrf_score`；词法只对 score>0 的块排序。
- 重排 `rag/reranker.py` 保留 RRF 共识排序并对人工 QA 补丁按比例提权（`× 1.15`）→ 邻页扩展 `rag/context.py`，上下文标记「人工补丁」；Chat 与全局资料库快查的同步 RAG 检索及 `read_task_file` 大文档解析均在 `asyncio.to_thread` 独立会话中执行，不阻塞事件循环。
- 全局资料库快查复用同一套混合检索与词法降级链路（Embedding 不可用或模型不匹配时自动降级为纯词法检索并显式提示）；PDF 目录（`extract_pdf_toc_headings`）与中文/编号标题支持跨页 `heading_path` 向下继承（含 `BLOCK_TABLE_PAGE`）；通用复合问句拆分为多子查询后，为每跳保留最低召回配额；模型适配器 `model/adapters.py` 按事件循环复用共享 `httpx.AsyncClient` 连接池并在应用关闭时回收。

#### 5.2.4 成果与复用

**图 4：Artifact / Skill / Library**

```mermaid
%%{init: {"flowchart": {"useMaxWidth": false}}}%%
flowchart LR
    A["TaskArtifacts.vue / ChatPanel.vue<br/>成果画布与一键转存"] --> B["artifact/service.py::append_artifact / create_from_message<br/>版本递增、citations 快照、current 指针"]
    B --> C["artifact/repository.py<br/>ArtifactSeries / Artifact"]
    B --> E2["docx_exporter.py<br/>DOCX / Markdown 导出"]
    B --> D["artifact/service.py::export_to_library<br/>导出当前版本"]
    D --> E["file/service.py::create_global_text_file<br/>内容寻址复用"]
    E --> F["File / Library<br/>作为普通文件复用"]
    S["SkillsView.vue<br/>Skill 库"] --> G["skill/service.py::create_skill<br/>Skill + SkillFile"]
    G --> H["skill/service.py::resolve_skill<br/>chat_prompts.py::build_messages"]
    H --> I["chat_turn.py<br/>引用或一键发送时进入上下文"]
```

- Artifact 按系列追加版本，`current` 指针只移动、不覆盖历史；前端 `TaskArtifacts.vue`（已拆出 `ArtifactReaderEditor` / `ArtifactDiffPanel` / `ArtifactRewriteModal`）提供交互式画布，支持 `[S#]` 点击跳原文/切片高亮、直接编辑保存新版本（自动继承当前 `citations`）、选中段落 AI 局部改写、按版本切换当前态与 LCS 行级 Diff；`export` 接口支持零新增依赖的 DOCX 导出与 Markdown 下载（项目维度提供 `GET /api/v1/projects/{id}/export` 整项目 `.zip` 归档导出）；`export_to_library` 导出的是当前版本快照，之后改版本不影响已导出文件。
- Skill 是全局能力库，文件附件与 System Prompt 在引用或按 Skill 一键发送时进入本轮上下文；不直接写入 Artifact。

---

## 6. 模块之间如何衔接

### 6.1 衔接机制

| 机制 | 使用位置 | 说明 |
|---|---|---|
| REST DTO | 前端 ↔ API | `frontend/src/api/types.ts` 与 Pydantic schema 对齐 |
| SSE 事件 | Chat | 前端解析事件，不把断流当失败 |
| 公开 Service 调用 | 后端模块之间 | 业务规则只在 Service，API 不跨模块写规则 |
| Repository + SQLAlchemy | Service → DB | 跨模块查询优先走目标模块公开 Service |
| 文件存储 | File/OCR/Artifact | 内容寻址，数据库只存 key/hash |
| JSON metadata | Message / usage | 工具步骤、文件/Skill 引用、usage 等松散扩展数据 |
| 统一异常 | API ↔ 前端 | `AppError` 映射为错误 envelope |
| 轮询 | OCR 前端 | `GET /files/{id}/ocr` 获取进度/当前页 |
| 轮询 | 知识库任务 | `GET /files/{id}/index`、`GET /knowledge/jobs/active`（阶段/页数/分流） |
| 队列 | 知识库 worker | PostgreSQL `FOR UPDATE SKIP LOCKED` 领取；SQLite 仅测试 |
| HTTP | RAG → Ollama 或 OpenAI 兼容 API | `POST /api/embed` 或 `POST /v1/embeddings` 生成 embedding |

### 6.2 依赖方向

```text
api/v1
  ├── conversation ──→ context / file / skill / artifact / model
  ├── ocr ───────────→ document / file / storage
  ├── rag ───────────→ ocr（file_pages）/ document / file / embeddings
  ├── conversation ──→ rag（召回上下文）
  ├── project ───────→ file / task / workspace
  ├── artifact ──────→ file（导出到 Library）
  └── task ──────────→ artifact / file / conversation（删除清理）
```

规则：

- API 只做参数校验、调用 Service、返回 DTO。
- Service 负责事务、状态机、引用检查。
- Repository 不跨模块直接互相调用；跨模块业务通过公开 Service。
- 前端类型与后端 Schema 分开维护，但字段必须一致。
- 任何新功能先判断属于哪个模块，避免在 API 层堆业务逻辑。

---

## 7. 状态、失败与安全

### 7.1 状态

- OCR Job：`pending → running → completed / failed / cancelled`；重启后残留任务标记 failed。
- 知识库任务：`pending → running → completed / failed / cancelled`，阶段 `queued → prepare_pages → normalize → chunk → embed → done`；心跳失联由 reaper 重排或标记 worker_lost。
- Artifact：版本只追加；current 指针移动，不覆盖历史，可携带可空 `citations` 引用快照。

### 7.2 失败

- 解析失败：显式 `FileParseError`；空文本不伪装成功。
- 模型失败：`ProviderError`；前端显示错误。
- 保存失败：Artifact 创建/转存或切片编辑嵌入失败时整体回滚并显式报错，不得产生半更新状态。
- 知识库索引失败：任务落 `error_code + error + retryable + retry_hint`，删除本次 auto 切片，人工/QA 保留。
- 前端 SSE 断开：重新拉取状态，不直接判定失败。

### 7.3 安全

- 工具只访问当前 Task 的可用文件/成果，以及用户在「工具库」中显式启用的外部 MCP 工具。
- 无 Shell、无任意文件系统、无未经人工确认的外部写；外部 MCP 工具仅本机非开放网络（`openWorldHint != true`）、显式 `readOnlyHint=true` 且非破坏性的默认直通，开放网络、远程 HTTP 服务、写操作与未标注工具默认走对话内嵌人工审批卡片（`ApprovalManager`），防止文档 Prompt Injection 借直通工具外发数据。
- URL 网页抓取仅允许 `http/https` 并严格校验解析 IP（含 `not ip.is_global` 与 IPv6 映射解包，拦截 `100.64.0.0/10` 等保留/内网段），请求层锁定已校验 IP（IP Pinning + HTTPS SNI）防 DNS Rebinding 并强制总耗时上限；文件原始预览接口（`GET /files/{id}/raw`）统一输出 `X-Content-Type-Options: nosniff` 与 `Content-Security-Policy: default-src 'none'; sandbox`，仅允许 PDF/纯文本 `inline`，HTML/SVG 强制 `attachment`；前端 Nginx 统一输出 CSP/安全响应头，Markdown 渲染禁用外链 `<img>` 自动请求，文档上下文以 `<document_context>` 隔离并声明非指令边界；MCP Streamable HTTP 允许个人本地 `localhost` / `127.0.0.1` / `host.docker.internal`，模型无权修改连接器配置，且 `stdio` / HTTP 响应均受 4 MiB 上限保护，对话中途实时复查策略降级；MCP `stdio` 子进程仅透传最小系统环境变量白名单与用户显式 `env`，绝不透传后端密钥，且后台并发排空 `stderr` 防死锁；`ApprovalManager` 通过事件循环线程安全唤醒机制与 `aclosing`/`try-finally` 清理隔离同步 HTTP 线程与异步 SSE 流；Docker 后端容器启动后立刻以 `setpriv` 降权至非 root `appuser`（UID 1000）运行。
- API Key、全局 `default_model` 存本地 `data/provider_config.json`，Embedding/OCR 运行时热配置存本地 `data/runtime_services.json`，MCP 连接器配置与凭证存本地 `data/mcp_config.json`；密钥文件采用加锁唯一临时文件原子写入并在 POSIX 下执行 `chmod 0600`（启动时亦巡检收紧既有文件权限），设置界面明示本地明文存储边界；接口仅返回掩码，日志脱敏 Key/Token/Secret 且不写全文/Prompt；模型下拉自动过滤 embedding / rerank / vision-only 等非对话模型。
- 单用户本地部署；无登录/权限系统；默认仅绑定回环地址，检测到非回环绑定或非本机 `CORS_ORIGINS` 时在启动日志输出显式安全警告。

---

## 8. 地基约定（v0.5.0 收口）

这一节记录「大面积功能开发之前已经统一的事实」，所有新模块必须遵守；与 §4/§6 冲突时以本节为准。

### 8.1 事务归属

- 一个 HTTP 写请求 = 一个事务，**由 Service 在返回前 `commit()`**；API 层只做参数校验与 DTO 转换，不出现 `db.commit()` / `db.rollback()`。
- 例外：长流程编排（Chat 落库、OCR / 知识库 worker）由编排者在检查点提交，必须覆盖失败路径。
- 只读接口不提交。
- 跨模块的「多步写入」必须收口到一个 Service 函数，不允许 API 层串联两个各自提交的 Service。

### 8.2 失败与降级可见

- 显式失败优先。只有具备明确兜底语义的降级才允许继续，且必须写进可观测位置：
  - Chat：`done` 事件与 assistant `metadata.degraded`（`kind` = `tools` / `context`）；`metadata.context.kind` 标明 `rag` / `full_chunks` / `full_text`；
  - 全局资料库快查：Embedding 不可用或模型不匹配时自动降级为纯词法检索，并在响应中显式标注 `lexical_fallback`；
  - 知识库：`index_jobs.error_code / retryable / retry_hint` + 页级失败计数；
  - 后台任务：失败写任务的 error 字段，不能只留日志。
- 日志只用于诊断，不能当作「失败已告知用户」的手段。

### 8.3 分层边界（可检查版本）

- 允许：跨模块 import `models`（ORM 行作为只读契约）、import 对方 `service` / `schemas`。
- 禁止：跨模块 import 对方的 `repository`；禁止绕过 Service 写对方模块的表。
- 共享基础设施：`core/*`、`shared/*`、`file/storage`、`document/*` 可被 Service 直接使用。
- 只读报表例外：`stats` 允许直接查询多模块模型（不写数据）。
- 已收敛的跨模块调用：`rag → ocr.service`、`task → project.service`、`project → file.service`。

### 8.4 配置面

- 所有运行参数只在 `core/config.py` 的 `Settings` 声明，环境变量同名覆盖；业务模块禁止 `os.getenv`。
- 新增参数必须同步 `.env.example`；容器内需要覆盖时同步 `docker-compose*.yml`。
- 知识库参数：`RAG_CHUNK_TARGET_CHARS`、`RAG_CHUNK_MIN_CHARS`、`RAG_ATOMIC_HARD_CAP_CHARS`、`RAG_TABLE_PAGE_CHUNK_CHARS`、`RAG_WORKER_COUNT`、`RAG_JOB_*`、`OFFICE_*`；OCR 参数含 `OCR_DPI`、`OCR_VLM_MAX_PIXELS`（单页图像像素上限）。

### 8.5 后台任务

- **载体**：OCR ThreadPoolExecutor、知识库 worker + reaper（asyncio + `to_thread`，基于 PostgreSQL `SKIP LOCKED`）、启动恢复（`recover_interrupted`）。旧 Execution 模块与进程内 Scheduler 已于 v0.9.2 按 [ADR-0022](adr/0022-personal-workspace-focus-and-single-track-chat.md) 移除。
- 单实例假设不变；知识库队列本身支持多进程领取，但 SSE / 事件总线仍是进程内。
- 进程内线程池 shutdown 后不可复用；新增后台任务必须自己管理生命周期。

### 8.6 质量验证与规模红线

- 自动化门禁（`.github/workflows/ci.yml`）：`scripts/check_version.py` 版本一致性校验、`scripts/export_openapi.py --check` 与 `npm run api:check` OpenAPI 契约防漂移校验、`ruff check`、SQLite 双路径单测、PostgreSQL 实库迁移与约束集成测试、前端 `typecheck / test:unit / build`，以及 Playwright Mock E2E（`core-flow.spec.ts`）与真实后端全栈冒烟 E2E（`scripts/run_fullstack_e2e.py` / `fullstack-smoke.spec.ts`）。
- 向量检索规模红线：当前采用 PostgreSQL JSON 向量 + Python 3.14 `math.sumprod`（零独立向量库）；约定**单库切片超过 20,000 条或检索端到端 P95 > 800ms** 时再评估引入 `pgvector`。
- 具体版本测试通过数与基准数据只记录在 [CHANGELOG.md](CHANGELOG.md) 对应发版条目中，不在本文件重复维护易过期数字。

---

## 9. 文档边界与事实源

| 文档 | 负责 | 不负责 | 更新时机 |
|---|---|---|---|
| `docs/ROADMAP.md` | 阶段总览、版本表、后续候选、文档维护约定 | 字段级设计、API 细节、完整阶段规格 | 阶段开始/结束时 |
| `docs/ARCHITECTURE.md` | 模块边界、依赖方向、关键流程、地基约定、文档边界 | 字段清单、页面细节 | 结构变化当次 |
| `docs/DATA_MODEL.md` | 实体关系、不变量、删除规则、迁移策略、阶段增量 | 接口参数、界面文案 | 表/规则变化当次 |
| `docs/adr/*` | 一条决策一个文件（背景/决策/后果） | 实现细节、字段清单 | 做出难逆决策时 |
| `docs/CHANGELOG.md` | 每版用户可见变更 | 架构细节 | 发布时 |
| `docs/archive/phase-N/` | 已交付阶段完整规格（冻结） | 现行规范 | 阶段交付后搬入 |
| `AGENTS.md` | 工程红线与协作约束 | 产品范围 | 需要改约束时（先提案） |
| `docs/archive/mvp/*` | 已交付 MVP 的历史快照 | 一切现行规范 | 只读，不再更新 |

- **事实优先级**：代码与迁移 > 设计文档 > `AGENTS.md` > 个人习惯。
- **单一事实源**：表结构以 `modules/*/models.py` + `alembic/versions/` 为准；API 以 FastAPI 路由/OpenAPI 为准；界面以 `frontend/src` 为准。
- **不复制**：同一事实只在一个文档详细写，其它文档只链接。
- **未实现标记**：living 文档可以写「已确认但未实现」的增量，但必须显式标注「未实现」，交付后回填实装补充。
