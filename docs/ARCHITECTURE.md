# ARCHITECTURE.md — mousehole 系统架构

**文档版本：** v0.5.0（Phase 7：知识库与数据治理已交付）
**状态：** living（长期维护）  
**最后更新：** 2026-12-01
**定位：** 当前系统的整体结构、仓库职责、四层技术边界与模块衔接方式。字段级细节以代码与迁移为准。  
**相关文档：** `ROADMAP.md`（阶段规划）、`DATA_MODEL.md`（数据不变量）、`UI_GUIDE.md`（界面）、`AGENTS.md`（工程约束）。

---

## 1. 系统定位与不变量

mousehole 是面向个人用户的 **Local-first AI Workspace**，采用**模块化单体**：单用户、本地部署优先，前端只通过 REST + SSE 访问后端。

任何阶段都不能破坏的不变量：

1. **分层方向**：`api → service → repository → infrastructure`；模块之间优先走公开 Service，Infrastructure 不得反向依赖业务。
2. **Execution 状态唯一来源**：状态只能由 Execution Service 修改；前端只读。
3. **工具受控**：模型只能调用 `TOOLS_SPEC` allowlist 内的工具，无 Shell、无任意文件系统、无未经确认的外部写。
4. **成果独立**：Artifact 不依赖 Conversation 存在；新版本不覆盖历史；来源可追溯。
5. **上下文显式**：可用上下文 ≠ 实际输入；必须按预算构建，禁止无预算拼接全文。
6. **失败显式**：解析、模型、保存失败必须显式失败并留痕；取消 ≠ 失败。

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
   │      └── Model Adapter → OpenAI / DeepSeek / Ollama
   │
   ├── OCR 任务线程（进程内）
   │      ├── PyMuPDF：PDF 页路由与渲染
   │      └── Qwen3-VL（Ollama OpenAI 兼容接口）：页图 OCR
   │
   └── 知识库 worker（进程内，v0.5.0）
          ├── PostgreSQL 队列（FOR UPDATE SKIP LOCKED）
          ├── Ollama bge-m3：embedding
          └── Ollama JSON 模式：文档标签
```

### 2.2 部署形态

- **生产**：`docker compose` 启动 frontend（Nginx）、backend、PostgreSQL。
- **开发**：`docker-compose.dev.yml` 启动 Vite dev server、FastAPI reload、PostgreSQL。
- **本地数据**：`data/`（配置）、`storage/`（文件字节）、PostgreSQL 数据卷。
- **模型**：DeepSeek/OpenAI 走外网；Ollama/Qwen3-VL 跑宿主机，容器通过 `host.docker.internal` 访问。
- **单实例假设**：进程内 Scheduler、进程内 OCR 任务线程；不做多副本调度。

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
│   ├── src/composables/     流式/执行状态
│   ├── src/stores/          Pinia 跨页状态
│   ├── src/router/          路由
│   ├── src/utils/           SSE、格式化、文件类型
│   └── src/styles/          设计 token 与全局 CSS
├── scripts/                 OCR CLI、备份/恢复、测试脚本
├── docs/                    ROADMAP / ARCHITECTURE / DATA_MODEL / UI_GUIDE
├── data/                    Provider 配置等本地数据（不入 Git）
├── storage/                 文件内容寻址存储（不入 Git）
├── docker-compose*.yml
├── .env.example
├── README.md
└── AGENTS.md
```

### 3.2 前端核心模块

```text
frontend/src/
├── api/            HTTP/SSE 客户端与 DTO（client/chat/endpoints/types）
├── composables/    Chat 流、Execution 进度
├── components/     ChatPanel / FilePreviewModal / TaskArtifacts / RunProgress /
│                   KnowledgeProgressDock
├── views/          TaskView / LibraryView / ProjectDetailView
├── stores/         app.ts、knowledge.ts（活跃知识库任务轮询）
└── utils/          sse.ts
```

### 3.3 后端 API 核心路由

```text
backend/app/api/v1/
├── chat.py          Chat HTTP/SSE
├── ocr.py           OCR / 页文本
├── files.py         文件 / Library
├── executions.py    Execution 创建/查询/SSE
├── tasks.py         Task CRUD
├── task_files.py    Task 可用文件
├── projects.py      Project / 项目文件
├── artifacts.py     成果系列/版本/导出
├── rag.py           知识库任务 / 切片治理 / 画像
└── supporting       skills / providers / models / stats / health
```

### 3.4 后端 modules 核心模块

```text
backend/app/modules/
├── conversation/    Chat 主干（chat_turn/chat_context/chat_prompts/tools）
├── context/         Task 可用文件与预算（service/builder）
├── document/        PDF/Word/Excel 解析（service/parsers/parsers_office/pdf_router/ocr_service/vlm_ocr）
├── ocr/             页文本与页面准备任务（service）
├── file/            文件与存储、文档画像（service/storage/profile_service/profile_models）
├── model/           Provider 与模型（service/adapters，JSON 模式）
├── rag/             知识库流水线（markdown_blocks/structure_chunker/queue/worker/tagging/
│                    service/chunk_service/embeddings/retriever/reranker/context）
├── execution/       状态机与流水线（service/pipeline/scheduler）
├── artifact/        成果系列/版本（service）
└── supporting       task / project / skill / workspace / stats
```

> 只给核心模块加注释；内部文件不逐行解释。`models.py` / `repository.py` / `schemas.py` 分别负责表结构、数据库查询、API DTO，跨模块优先调用 `service.py`。

---

## 4. 四层架构

### 4.1 前端层（Vue 3 SPA）

| 模块 | 技术 | 用途 |
|---|---|---|
| 页面与组件 | Vue 3.5 + TypeScript | 页面、消息、文件预览、成果展示 |
| 构建与开发 | Vite 6 | 开发服务器与生产构建 |
| 路由 | Vue Router 4 | 页面导航 |
| 跨页状态 | Pinia 2 | 用户偏好、共享状态 |
| HTTP / SSE | 原生 `fetch` + 自定义 SSE 解析 | Chat、Execution、OCR/RAG 进度 |
| 样式 | 原生 CSS 变量 | 暗色单主题、桌面优先 |
| 测试 | Vitest 5 + Playwright | 单元测试与 E2E |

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
| PDF 处理 | PyMuPDF + pypdf | 页文本、页图渲染 |
| Office 解析 | python-docx + openpyxl | Word/Excel → Markdown |
| RAG | 结构分片 + bge-m3 | 分片、embedding、检索 |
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
| 流式接口 | SSE（`text/event-stream`） | Chat、Execution 进度 |
| DTO | Pydantic v2 | 请求/响应契约 |
| 错误 | 统一错误 envelope | code / message / details |
| 请求追踪 | Request ID | 日志关联 |

```text
前端
  ↓
/api/v1
  ├─ Workspace / Project / Task
  ├─ File / OCR / RAG
  ├─ Chat / Execution
  ├─ Artifact / Skill
  └─ Provider / Model / Stats / Health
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
  ├─ Execution / Artifact / Skill
  ├─ file_pages / ocr_jobs
  ├─ file_chunks / chunk_embeddings / index_jobs（队列 + 阶段 + 页级进度）
  └─ file_profiles（物理属性 + LLM 标签 + 人工修正）

File service ──→ storage/objects：原始文件字节
Config ────────→ .env / data/provider_config.json
```

---

## 5. 核心链路

### 5.1 整体链路与模块

```text
前端入口：frontend/src/components/ChatPanel.vue
         frontend/src/api/chat.ts
后端入口：backend/app/api/v1/chat.py
主干文件：backend/app/modules/conversation/chat_turn.py
```

`chat.py` 只负责 HTTP/SSE；一条消息怎么处理由 `chat_turn.py` 驱动。

#### 5.1.1 整体链路（代码块）

```text
用户请求
├─ Chat：ChatPanel → POST /tasks/{id}/messages
├─ PDF 页面准备：FilePreviewModal → POST /files/{id}/ocr
├─ RAG 索引：FilePreviewModal → POST /files/{id}/index
├─ Execution：TaskView / Chat 工具 → POST /tasks/{id}/executions
└─ 文件：Library / Project → POST /files

文件服务
  file/service.py：上传、哈希、内容寻址存储、Library/Project/Task 引用
        ↓
页面准备（PDF）
  ocr/service.py + document/：按页选择文本层或 Qwen3-VL，写入 file_pages
        ↓
RAG 索引
  rag/service.py：file_pages → LangChain 分片 → Ollama bge-m3 → chunks + embeddings
        ↓
Chat / Execution
  Chat：conversation/chat_turn.py → RAG 或全文上下文 → chat_prompts.py → model/service.py
  Execution：execution/service.py → scheduler.py → pipeline.py → model/service.py
        ↓
结果
  Message + citations / Artifact
        ↓
SSE / API 返回前端
```

Chat 与 Execution 是两条消费链路；它们共用文件、页面准备、RAG 索引和模型能力，但分别产出消息与成果。


#### 5.1.2 独立功能模块（流程图）

**图 1：Chat 一条消息**

```mermaid
%%{init: {"flowchart": {"useMaxWidth": false}}}%%
flowchart TD
    A["ChatPanel.vue<br/>输入、流式消息展示"] --> B["chat.py::send_message<br/>接收请求、返回 SSE"]
    B --> C["chat_turn.py::prepare_chat_turn<br/>收集上下文、构建调用计划"]
    C --> QRY["query.py::build_retrieval_queries<br/>追问改写、多专业 query"]
    QRY --> D{"chat_context.py::_try_rag_context<br/>判断是否走 RAG"}
    D -->|是| E["retriever.py::retrieve_many<br/>RRF 候选召回 top20"]
    E --> F["reranker.py::rerank<br/>相关性重排 top12"]
    F --> G["context.py::build_chat_context<br/>邻页扩展、组装 [S1]"]
    D -->|否| H{"chat_context.py::_read_text<br/>有页文本?"}
    H -->|是| I["service.py::get_pages_text<br/>读取页级文本"]
    H -->|否| J{"chat_context.py::_render_context<br/>原文件 > 10MB?"}
    J -->|是| K["标记 skipped<br/>提示 read_task_file"]
    J -->|否| L["parsers.py::parse_pdf<br/>解析原文"]
    G --> M["chat_prompts.py::build_messages<br/>系统提示 + 历史"]
    I --> M
    L --> M
    K --> M
    M --> N{"mode == work?"}
    N -->|chat| O["service.py::stream_chat<br/>流式生成回答"]
    N -->|work| P["service.py::complete_chat<br/>工具 pre-pass（最多 4 轮）"]
    P --> O
    O --> CIT["citations.py::extract_citations<br/>提取并校验 [S#]"]
    CIT --> R["service.py::append_message<br/>保存消息 + SSE"]
```

**图 2：PDF 页面准备**

```mermaid
%%{init: {"flowchart": {"useMaxWidth": false}}}%%
flowchart TD
    A["FilePreviewModal.vue::startOcr<br/>发起页面准备并轮询"] --> B["ocr.py::start_ocr<br/>创建任务、返回任务摘要"]
    B --> C["service.py::start_job<br/>落库 pending、提交后台任务"]
    C --> D["pdf_router.py::inspect_pdf<br/>逐页计算图片覆盖率"]
    D --> E{"coverage >= 70?"}
    E -->|是| F["vlm_ocr.py::VlmOcrClient.recognize_page<br/>Qwen3-VL 识别页图"]
    E -->|否| G["service.py::run_job<br/>PyMuPDF 提取文本层"]
    F --> H["file_pages 表<br/>写入页文本"]
    G --> H
    H --> I["service.py::run_job<br/>完成任务、记录失败页"]
    I --> J["service.py::invalidate_file<br/>旧 RAG 索引失效"]
    H --> K["FilePreviewModal.vue::startPolling<br/>轮询 GET /files/{id}/ocr"]
```

**图 3：RAG 索引与召回**

```mermaid
%%{init: {"flowchart": {"useMaxWidth": false}}}%%
flowchart TD
    subgraph INDEX["索引侧"]
        A["FilePreviewModal.vue::startIndex<br/>发起索引并轮询"] --> B["rag.py::start_index<br/>创建索引任务"]
        B --> C["service.py::start_job<br/>检查页文本、落库任务"]
        C --> D["service.py::run_job<br/>读取页文本、调度索引"]
        D --> E["chunker.py::split_pages<br/>LangChain 分片"]
        E --> F["file_chunks 表<br/>写入分片、页码"]
        F --> G["embeddings.py::EmbeddingClient.embed_texts<br/>Ollama bge-m3 向量化"]
        G --> H["chunk_embeddings 表<br/>写入 JSON 向量"]
        H --> I["service.py::run_job<br/>更新 index_jobs 完成"]
        I --> J["FilePreviewModal.vue::startIndexPolling<br/>轮询 GET /files/{id}/index"]
    end

    subgraph QUERY["提问侧"]
        Q["用户问题"] --> R["retriever.py::retrieve_many<br/>RRF 候选召回 top20"]
        R --> S["reranker.py::rerank<br/>相关性重排 top12"]
        S --> T["context.py::build_chat_context<br/>邻页扩展、[S1] 上下文"]
    end

    H -.-> R
    T --> U["Chat 生成 + Citation<br/>模型回答并返回来源"]
```

**图 4：Execution 确定性 Pipeline**

```mermaid
%%{init: {"flowchart": {"useMaxWidth": false}}}%%
flowchart LR
    A["TaskView<br/>选择任务、触发生成"] --> B["endpoints.ts::createExecution<br/>调用创建接口"]
    B --> C["executions.py::create_execution<br/>校验任务、创建 Execution"]
    C --> D["service.py::create_execution<br/>落库 pending"]
    D --> E["scheduler.py::enqueue<br/>提交后台队列"]
    E --> F["pipeline.py::run_execution<br/>RAG/解析→构建上下文"]
    F --> G["service.py::stream_chat<br/>模型生成"]
    G --> H["service.py::append_artifact<br/>保存版本化成果"]
    H --> I["RunProgress.vue<br/>SSE 展示进度/结果"]
    I --> A
```

#### 5.1.3 核心数据落点

```text
files → file_pages → file_chunks → chunk_embeddings
messages.metadata.citations：本轮引用来源
executions → artifacts：执行产物
```

Chat 回答落在 Message；Execution 结果落在 Artifact；页面文本、RAG 分片与向量都是可重建的派生数据。

### 5.2 Chat：行为约束

- 对话模式无工具；工作模式工具由模型决定。
- 历史只取 `context_start_sequence` 之后、最近 `CHAT_HISTORY_LIMIT` 条。
- 工具失败显式回传，不伪装成功。
- 自动文件上下文与工具读取是两条路径：前者由 `chat_context.py` 处理，后者由模型主动调用 `read_task_file`。
- 长文档优先 RAG（已索引块 ≥ `rag_min_chunks`）；小文档继续全文，不能把两者混成一条无预算的全文拼接。
- RAG 路径只允许引用本轮片段编号 `[S1]`，全文路径兼容 `[文件名 p.N]`；服务端校验后才写入 `metadata.citations`。
- `citation_status` 为 `missing/partial` 时前端显示“未找到可核验引用/部分引用无法核验”，不把无依据回答伪装成有来源。

### 5.3 Execution（确定性 Pipeline）

```text
TaskView / RunProgress
→ POST /tasks/{id}/executions
→ execution service + scheduler
→ pipeline:
   resolve_files → parse_documents → build_context
   → model_call → generate_artifact → save_artifact → complete
```

依赖模块：`context`、`document`、`file`、`model`、`artifact`、`skill`、`task`。  
Execution 状态只由 `execution/service.py` 修改，SSE 只做进度通知。

### 5.4 文件 / 项目 / OCR

```text
LibraryView / ProjectDetail / FilePreviewModal
→ /api/v1/files、/api/v1/projects/{id}/files
→ file service：
   上传 → 存储 → File 行 → ProjectFile/TaskFileOverride
   项目私有文件：is_temporary + owner_project_id；不进入 Library

PDF 页准备：
→ POST /files/{id}/ocr
→ ocr service：
   document.pdf_router（页级图像覆盖率）
   → text 页：PyMuPDF 提取
   → OCR 页：PyMuPDF 渲染 → vlm_ocr（Qwen3-VL）
   → file_pages 落库 + ocr_jobs 进度
→ GET /files/{id}/pages
→ GET /files/{id}/content 优先返回页文本
```

### 5.5 Artifact / Skill / Library

```text
TaskArtifacts
→ /artifact-series、/artifacts
→ artifact service（版本、current 指针、来源）
→ 存入 Library：artifact service → file service（内容寻址复用）

SkillsView / Chat +
→ skill service（Skill 定义、文件附件、Task 引用）
```

### 5.6 知识库流水线（v0.5.0）

```text
文件（PDF / Word / Excel / Markdown / TXT...）
→ document：PDF 页文本（native / OCR）或 Office → Markdown
→ rag/markdown_blocks.py：结构块（heading/paragraph/list/table/code/math/table_page）
   + heading_path + page_start/page_end
→ rag/structure_chunker.py：结构优先 + 递归兜底
   目标 800 字 / 最小 200 / 原子硬上限 4000 / 兜底重叠 80
   真实表格·代码·公式原子；PDF 表格页按行切到 900
→ file_chunks（page_start/page_end/heading_path/block_type/chunk_kind/is_manual）
→ rag/embeddings.py（Ollama bge-m3）
→ chunk_embeddings（PostgreSQL JSON 向量）
→ rag/tagging.py（JSON 模式 + Pydantic）：doc_type/keywords/summary/language
→ file_profiles（物理属性 + 标签 + user_edited）
→ index_jobs：completed / done
```

召回侧不变：`retriever`（RRF）→ `reranker`（向量 + 关键词）→ `context`（邻页扩展 + `[S1]` + heading_path）→ `citations` 校验。QA 补丁在 rerank 中加权，上下文标记「人工补丁」。

入口：

```http
POST /api/v1/files/{file_id}/index          # 202，创建知识库任务
GET  /api/v1/files/{file_id}/index          # 阶段/页数/分流/chunks
POST /api/v1/files/{file_id}/index/retry    # 失败/取消任务重试
POST /api/v1/files/{file_id}/index/cancel   # 取消
GET  /api/v1/knowledge/jobs/active          # 浮窗进度
GET  /api/v1/files/{file_id}/chunks         # 切片列表
PATCH /api/v1/files/{file_id}/chunks/{id}   # 编辑并同步重嵌入
POST /api/v1/files/{file_id}/chunks         # QA 补丁
DELETE /api/v1/files/{file_id}/chunks/{id}  # 删除切片
GET/PATCH /api/v1/files/{file_id}/profile   # 文档画像 / 人工修正
POST /api/v1/files/{file_id}/profile/refresh
```

规则：

- 任务只能通过 `rag/queue.py` 流转；PostgreSQL 用 `FOR UPDATE SKIP LOCKED` 领取；
- 任务状态 `pending → running → completed / failed / cancelled`；阶段 `queued → prepare_pages → normalize → chunk → embed → tag → done`；
- 页级进度逐页镜像到任务（`native_pages / ocr_pages / failed_pages`），失败带 `error_code + retry_hint`；
- 重索引只重建 `auto && !is_manual`，人工/QA 切片永久保留；编辑必须先嵌入成功再落库；
- 真实 Markdown 表格/代码/公式不内部截断；PDF 表格页按行切分但不丢行；
- 切片不跨页，`page_start` 即引用页；人工/QA 切片编号从 1,000,000 起；
- 打标失败只影响 `file_profiles.meta_status`，不影响索引；`user_edited=true` 时不覆盖人工字段；
- 召回默认 `top20`、重排 `top12`、页窗口扩展；只有索引块达到 `rag_min_chunks` 才优先走 RAG；
- OCR 页图按 `OCR_VLM_MAX_PIXELS` 上限降采样后送 VLM，避免图片 token 挤满上下文返回空文本；
- embedding 使用本地 Ollama `bge-m3`，不引入 pgvector/外部向量库；
- Execution 复用同一套 RAG 上下文，未索引时回退全文/摘要 Pipeline。

---

## 6. 模块之间如何衔接

### 6.1 衔接机制

| 机制 | 使用位置 | 说明 |
|---|---|---|
| REST DTO | 前端 ↔ API | `frontend/src/api/types.ts` 与 Pydantic schema 对齐 |
| SSE 事件 | Chat / Execution | 前端解析事件，不把断流当失败 |
| 公开 Service 调用 | 后端模块之间 | 业务规则只在 Service，API 不跨模块写规则 |
| Repository + SQLAlchemy | Service → DB | 跨模块查询优先走目标模块公开 Service |
| 文件存储 | File/OCR/Artifact | 内容寻址，数据库只存 key/hash |
| JSON metadata | Message / usage | 工具步骤、文件/Skill 引用、usage 等松散扩展数据 |
| 统一异常 | API ↔ 前端 | `AppError` 映射为错误 envelope |
| 轮询 | OCR 前端 | `GET /files/{id}/ocr` 获取进度/当前页 |
| 轮询 | 知识库任务 | `GET /files/{id}/index`、`GET /knowledge/jobs/active`（阶段/页数/分流） |
| 队列 | 知识库 worker | PostgreSQL `FOR UPDATE SKIP LOCKED` 领取；SQLite 仅测试 |
| HTTP | RAG → Ollama | `POST /api/embed` 生成 embedding；`/api/chat` JSON 模式打标 |

### 6.2 依赖方向

```text
api/v1
  ├── conversation ──→ context / file / skill / artifact / execution / model
  ├── execution ─────→ context / document / file / model / artifact / skill / task
  ├── ocr ───────────→ document / file / storage
  ├── rag ───────────→ ocr（file_pages）/ document / file（profile）/ embeddings / model
  ├── conversation ──→ rag（召回上下文）
  ├── project ───────→ file / task / workspace
  ├── artifact ──────→ file（导出到 Library）
  └── task ──────────→ artifact / execution / file / conversation（删除清理）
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

- Execution：`pending → running → completed / failed / cancelled`；取消 ≠ 失败。
- OCR Job：`pending → running → completed / failed`；重启后残留任务标记 failed。
- 知识库任务：`pending → running → completed / failed / cancelled`，阶段 `queued → prepare_pages → normalize → chunk → embed → tag → done`；心跳失联由 reaper 重排或标记 worker_lost。
- 文档画像：`meta_status = pending / running / completed / failed / skipped`；skipped 表示未配置模型。
- Artifact：版本只追加；current 指针移动，不覆盖历史。

### 7.2 失败

- 解析失败：显式 `FileParseError`；空文本不伪装成功。
- 模型失败：`ProviderError`；前端显示错误。
- 保存失败：不把 Execution 标记 completed。
- 知识库索引失败：任务落 `error_code + error + retryable + retry_hint`，删除本次 auto 切片，人工/QA 保留。
- 打标失败：只影响 `file_profiles.meta_status`，索引仍成功。
- 切片编辑嵌入失败：整体回滚并返回 502，文本与向量不得半更新。
- 前端 SSE 断开：重新拉取状态，不直接判定失败。

### 7.3 安全

- 工具只访问当前 Task 的可用文件/成果/执行。
- 无 Shell、无任意文件系统、无外部写。
- API Key 只存 `data/provider_config.json`；日志不写 Key/全文/Prompt。
- 单用户本地部署；无登录/权限系统。

---

## 8. 地基约定（v0.5.0 收口）

这一节记录「大面积功能开发之前已经统一的事实」，所有新模块必须遵守；与 §4/§6 冲突时以本节为准。

### 8.1 事务归属

- 一个 HTTP 写请求 = 一个事务，**由 Service 在返回前 `commit()`**；API 层只做参数校验与 DTO 转换，不出现 `db.commit()` / `db.rollback()`。
- 例外：长流程编排（Execution Pipeline、Chat 落库、OCR / 知识库 worker）由编排者在检查点提交，必须覆盖失败路径。
- 只读接口不提交。
- 跨模块的「多步写入」必须收口到一个 Service 函数，不允许 API 层串联两个各自提交的 Service。

### 8.2 失败与降级可见

- 显式失败优先。只有具备明确兜底语义的降级才允许继续，且必须写进可观测位置：
  - Chat：`done` 事件与 assistant `metadata.degraded`（`kind` = `tools` / `context`）；`metadata.context.kind` 标明 `rag` / `full_text`；
  - Execution：降级原因写入对应 `ExecutionStep.output_summary`；
  - 知识库：`index_jobs.error_code / retryable / retry_hint` + 页级失败计数；`file_profiles.meta_status` 记录 failed/skipped；
  - 后台任务：失败写任务的 error 字段，不能只留日志。
- 入队失败：`scheduler.enqueue_safely` 返回 False 并记录；Execution 保持 pending。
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
- 知识库参数：`RAG_CHUNK_TARGET_CHARS`、`RAG_CHUNK_MIN_CHARS`、`RAG_ATOMIC_HARD_CAP_CHARS`、`RAG_TABLE_PAGE_CHUNK_CHARS`、`RAG_WORKER_COUNT`、`RAG_JOB_*`、`META_TAGGING_*`、`OFFICE_*`；OCR 参数含 `OCR_DPI`、`OCR_VLM_MAX_PIXELS`（单页图像像素上限）。

### 8.5 后台任务

- 载体：Execution Scheduler（asyncio）、OCR ThreadPoolExecutor、知识库 worker + reaper（asyncio + `to_thread`）、启动恢复（`recover_interrupted`）。
- 单实例假设不变；知识库队列本身支持多进程领取，但 SSE / 事件总线仍是进程内。
- 进程内线程池 shutdown 后不可复用；新增后台任务必须自己管理生命周期。

### 8.6 基线测试

- SQLite：**237 passed**（`pytest -m "not postgres"`）。
- Postgres：**63 passed**（需要一次性测试库；`scripts/test.ps1 -Postgres`）。
- 前端：单元测试 **88 passed**、E2E **3 passed（1 skipped real-model）**。
- 核心规则（状态流转、引用检查、降级可见、事务归属、SKIP LOCKED、切片生命周期）必须有测试；`tests/test_foundation_contracts.py`、`tests/test_postgres_knowledge_queue.py` 是示例。

---

## 9. 文档边界与事实源

| 文档 | 负责 | 不负责 | 更新时机 |
|---|---|---|---|
| `docs/ROADMAP.md` | 阶段目标、范围、验收、后置项、阶段流程与文档规则 | 字段级设计、API 细节 | 阶段开始/结束时 |
| `docs/ARCHITECTURE.md` | 模块边界、依赖方向、关键流程、地基约定、文档边界 | 字段清单、页面细节 | 结构变化当次 |
| `docs/DATA_MODEL.md` | 实体关系、不变量、删除规则、迁移策略、阶段增量 | 接口参数、界面文案 | 表/规则变化当次 |
| `docs/UI_GUIDE.md` | 页面地图、交互红线 | 后端规则 | 前端任务时 |
| `AGENTS.md` | 工程红线与协作约束 | 产品范围 | 需要改约束时（先提案） |
| `docs/archive/mvp/*` | 已交付 MVP 的历史快照 | 一切现行规范 | 只读，不再更新 |
| `docs/notes/PROJECT_LEARNING_GUIDE.md` | 学习笔记 | 规范 | 非规范，随时可写 |

- **事实优先级**：代码与迁移 > 设计文档 > `AGENTS.md` > 个人习惯。
- **单一事实源**：表结构以 `modules/*/models.py` + `alembic/versions/` 为准；API 以 FastAPI 路由/OpenAPI 为准；界面以 `frontend/src` 为准。
- **不复制**：同一事实只在一个文档详细写，其它文档只链接。
- **未实现标记**：living 文档可以写「已确认但未实现」的增量，但必须显式标注「未实现」，交付后回填实装补充。
