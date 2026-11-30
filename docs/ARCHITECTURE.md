# ARCHITECTURE.md — mousehole 系统架构

**文档版本：** v0.4.0（Phase 6：OCR / Citation / RAG 主链路已交付）
**状态：** living（长期维护）  
**最后更新：** 2026-11-30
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
   └── OCR 任务线程（进程内）
          ├── PyMuPDF：PDF 页路由与渲染
          └── Qwen3-VL（Ollama OpenAI 兼容接口）：页图 OCR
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
├── components/     ChatPanel / FilePreviewModal / TaskArtifacts / RunProgress
├── views/          TaskView / LibraryView / ProjectDetailView
├── stores/         app.ts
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
└── supporting       skills / providers / models / stats / health
```

### 3.4 后端 modules 核心模块

```text
backend/app/modules/
├── conversation/    Chat 主干（chat_turn/chat_context/chat_prompts/tools）
├── context/         Task 可用文件与预算（service/builder）
├── document/        PDF/文本解析（service/parsers/pdf_router/ocr_service/vlm_ocr）
├── ocr/             页文本与任务（service）
├── file/            文件与存储（service/storage）
├── model/           Provider 与模型（service/adapters）
├── rag/             RAG 分片/索引/召回（chunker/embeddings/service/retriever/reranker/context）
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
| RAG | LangChain splitter + bge-m3 | 分片、embedding、检索 |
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
  └─ file_chunks / chunk_embeddings / index_jobs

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

### 5.6 RAG（分片 → 索引 → 召回 → 重排 → 生成）

```text
file_pages
→ rag/chunker.py（LangChain RecursiveCharacterTextSplitter）
→ file_chunks（每块保留 page_start/page_end）
→ rag/embeddings.py（Ollama bge-m3）
→ chunk_embeddings（PostgreSQL JSON 向量）
→ rag/query.py（多轮追问改写 / 多专业多 query）
→ rag/retriever.py::retrieve_many（RRF 融合召回）
→ rag/reranker.py（向量分 + 关键词分融合，保留 top12）
→ rag/context.py（邻页扩展 + [S1] 片段编号 + citation 来源）
→ chat_prompts.py（RAG Citation Prompt）
→ Chat 回答
→ citations.py 校验 [S1] + citation_status
```

向量没有独立数据库：`chunk_embeddings.vector` 就是 PostgreSQL 中的 JSON 浮点数组；数据库文件由 `pgdata` 卷持久化。

入口：

```http
POST /api/v1/files/{file_id}/index   # 建立 RAG 索引
GET  /api/v1/files/{file_id}/index   # 查询索引任务
```

规则：

- 索引输入必须是 `file_pages`；没有页文本先做页面准备；
- 召回默认 `top20`，重排保留 `top12`，再按页窗口扩展邻页；
- 多轮追问会合并上一轮用户问题；多专业问题会生成多个 query 后 RRF 融合；
- 只有已索引块达到 `rag_min_chunks` 才优先走 RAG，小文档继续全文；
- 召回按当前 Task 可用文件过滤，不跨 Task 读取；
- embedding 使用本地 Ollama `bge-m3`，不引入 pgvector/外部向量库；
- embedding/索引失败显式记录，不能冒充完成；
- Execution 已复用 RAG 上下文，未索引时回退原全文/摘要 Pipeline。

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
| 轮询 | RAG 索引 | `GET /files/{id}/index` 获取索引进度 |
| HTTP | RAG → Ollama | `POST /api/embed` 生成 embedding |

### 6.2 依赖方向

```text
api/v1
  ├── conversation ──→ context / file / skill / artifact / execution / model
  ├── execution ─────→ context / document / file / model / artifact / skill / task
  ├── ocr ───────────→ document / file / storage
  ├── rag ───────────→ ocr（file_pages）/ file / embeddings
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
- Artifact：版本只追加；current 指针移动，不覆盖历史。

### 7.2 失败

- 解析失败：显式 `FileParseError`；空文本不伪装成功。
- 模型失败：`ProviderError`；前端显示错误。
- 保存失败：不把 Execution 标记 completed。
- 前端 SSE 断开：重新拉取状态，不直接判定失败。

### 7.3 安全

- 工具只访问当前 Task 的可用文件/成果/执行。
- 无 Shell、无任意文件系统、无外部写。
- API Key 只存 `data/provider_config.json`；日志不写 Key/全文/Prompt。
- 单用户本地部署；无登录/权限系统。
