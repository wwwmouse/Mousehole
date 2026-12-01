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
          └── Ollama bge-m3：embedding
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
├── rag.py           知识库任务 / 切片治理
└── supporting       skills / providers / models / stats / health
```

### 3.4 后端 modules 核心模块

```text
backend/app/modules/
├── conversation/    Chat 主干（chat_turn/chat_context/chat_prompts/tools）
├── context/         Task 可用文件与预算（service/builder）
├── document/        PDF/Word/Excel 解析（service/parsers/parsers_office/pdf_router/ocr_service/vlm_ocr）
├── ocr/             页文本与页面准备任务（service）
├── file/            文件与存储（service/storage）
├── model/           Provider 与模型（service/adapters）
├── rag/             知识库流水线（markdown_blocks/structure_chunker/queue/worker/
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
  └─ file_chunks / chunk_embeddings / index_jobs（队列 + 阶段 + 页级进度）

File service ──→ storage/objects：原始文件字节
Config ────────→ .env / data/provider_config.json
```

---

## 5. 核心链路

### 5.1 整体链路

```mermaid
%%{init: {"flowchart": {"useMaxWidth": false}}}%%
flowchart LR
    U[用户] --> T[Task 工作区]
    T --> C[Chat 对话]
    T --> E[Execution 执行]
    F[文件 / Library] --> K[知识库]
    K --> C
    K --> E
    C --> M[Message]
    E --> A[Artifact]
    A --> L[Library 复用]
    L --> F
```

Chat 与 Execution 是两条消费链路：前者产出消息与引用，后者产出可追溯的成果。它们共用文件、页面准备、知识库与模型能力，但状态与产物互不混用。

| 数据 | 作用 | 是否派生 |
|---|---|---|
| `files` | 用户上传的原始文件，内容寻址存储 | 否，事实源 |
| `file_pages` | PDF 页文本（文本层或 OCR） | 是，可重建 |
| `file_chunks` / `chunk_embeddings` | 检索切片与向量 | 是，可重建 |
| `messages` | 对话消息与引用元数据 | 否，对话结果 |
| `executions` / `artifacts` | 运行记录与版本化成果 | 否，运行结果 |

### 5.2 功能模块

#### 5.2.1 Chat：一条消息如何被组织

```mermaid
%%{init: {"flowchart": {"useMaxWidth": false}}}%%
flowchart TD
    A[任务消息] --> B[上下文编排]
    B --> C{已索引且达到阈值?}
    C -->|是| D[RAG 召回 → 重排 → 邻页扩展]
    C -->|否| E[页文本 / 原文件解析]
    D --> F[Prompt 组装]
    E --> F
    F --> G[模型流式生成]
    G --> H[Citation 校验]
    H --> I[Message + 引用]
```

关键规则：

- 对话模式不启用工具；工作模式由模型决定是否调用工具，工具失败显式回传。
- 自动文件上下文与 `read_task_file` 是两条路径：前者受上下文预算约束，后者由模型主动读取。
- 长文档达到 `rag_min_chunks` 后优先 RAG；短文档继续全文，不把两者混成无预算的全文拼接。
- 回答中的 `[S#]` 由服务端校验后才写入引用；缺失或部分无法核验时前端明确提示，不伪装成有来源。

#### 5.2.2 Execution：确定性运行

```mermaid
%%{init: {"flowchart": {"useMaxWidth": false}}}%%
flowchart LR
    A[触发执行] --> B[创建 pending]
    B --> C[调度器领取]
    C --> D[解析文件 / 组织上下文]
    D --> E[模型生成]
    E --> F[写入 Artifact 版本]
    F --> G[completed]
    C -.->|取消| H[cancelled]
```

- 执行按固定阶段推进：解析文件 → 构建上下文 → 模型调用 → 生成成果；每一步都落库，失败不跳过后续状态。
- 状态只由 Execution Service 修改；SSE 只负责进度通知，断流不等于失败。
- 运行前记录文件快照，运行结果进入 Artifact，不写入对话。

#### 5.2.3 文件与页面准备

```mermaid
%%{init: {"flowchart": {"useMaxWidth": false}}}%%
flowchart TD
    U[上传] --> F[File + 内容寻址]
    F --> P{PDF?}
    P -->|是| R[页级路由]
    R -->|文本层| T[PyMuPDF 提取]
    R -->|扫描页| V[VLM OCR]
    T --> PG[file_pages]
    V --> PG
    P -->|否| M[Office / Markdown]
    M --> K[知识库]
    PG --> K
```

- 文件只存一份：Library 文件、项目私有文件、Task 临时文件都是同一张 `files` 表，通过引用关系区分作用域。
- PDF 按页判断文本层或 OCR：覆盖率低于阈值走 VLM，页文本写入 `file_pages`；Office/Word/Excel 先转 Markdown。
- 页文本是派生数据，原文件仍是唯一事实源；重新页面准备会让旧索引失效。

#### 5.2.4 知识库：索引与召回

```mermaid
%%{init: {"flowchart": {"useMaxWidth": false}}}%%
flowchart TD
    F[文件] --> MD[统一 Markdown]
    MD --> B[结构块 + 标题层级]
    B --> C[结构优先 / 递归兜底]
    C --> FC[file_chunks]
    FC --> V[bge-m3 向量]
    V --> CE[chunk_embeddings]
    Q[问题] --> RT[RRF 召回]
    RT --> RR[重排]
    RR --> CT[上下文 + 引用]
    CE -.-> RT
```

| 规则 | 含义 |
|---|---|
| 结构优先 | 标题、段落、列表优先保留；超长段落按段落 → 换行 → 句末标点 → 字符数递归切 |
| 原子保护 | 真实表格/代码/公式内部不截断；PDF 表格页按行切到 900 字，避免整页向量稀释 |
| 页边界 | 默认不跨页，保证引用页码准确；跨页原子块保留起止页 |
| 人工兜底 | 人工切片与 QA 补丁永久保留，重索引只重建自动切片；QA 召回时加权 |

索引任务通过 PostgreSQL `FOR UPDATE SKIP LOCKED` 队列领取，阶段为 `queued → prepare_pages → normalize → chunk → embed → done`；失败/取消只删除自动切片，人工与 QA 保留。

#### 5.2.5 成果与复用

```mermaid
%%{init: {"flowchart": {"useMaxWidth": false}}}%%
flowchart LR
    X[Chat / Execution] --> A[Artifact 系列]
    A --> V[版本 + current 指针]
    A --> L[存入 Library]
    L --> F[File]
    F --> T[后续 Task]
    S[Skill] --> X
```

- Artifact 按系列追加版本，`current` 指针只移动、不覆盖历史；导出到 Library 是快照，之后改版本不影响已导出文件。
- Skill 是全局能力库，文件附件与 System Prompt 在引用时进入本轮上下文；不直接写入 Artifact。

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
| HTTP | RAG → Ollama | `POST /api/embed` 生成 embedding |

### 6.2 依赖方向

```text
api/v1
  ├── conversation ──→ context / file / skill / artifact / execution / model
  ├── execution ─────→ context / document / file / model / artifact / skill / task
  ├── ocr ───────────→ document / file / storage
  ├── rag ───────────→ ocr（file_pages）/ document / file / embeddings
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
- 知识库任务：`pending → running → completed / failed / cancelled`，阶段 `queued → prepare_pages → normalize → chunk → embed → done`；心跳失联由 reaper 重排或标记 worker_lost。
- Artifact：版本只追加；current 指针移动，不覆盖历史。

### 7.2 失败

- 解析失败：显式 `FileParseError`；空文本不伪装成功。
- 模型失败：`ProviderError`；前端显示错误。
- 保存失败：不把 Execution 标记 completed。
- 知识库索引失败：任务落 `error_code + error + retryable + retry_hint`，删除本次 auto 切片，人工/QA 保留。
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
  - 知识库：`index_jobs.error_code / retryable / retry_hint` + 页级失败计数；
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
- 知识库参数：`RAG_CHUNK_TARGET_CHARS`、`RAG_CHUNK_MIN_CHARS`、`RAG_ATOMIC_HARD_CAP_CHARS`、`RAG_TABLE_PAGE_CHUNK_CHARS`、`RAG_WORKER_COUNT`、`RAG_JOB_*`、`OFFICE_*`；OCR 参数含 `OCR_DPI`、`OCR_VLM_MAX_PIXELS`（单页图像像素上限）。

### 8.5 后台任务

- 载体：Execution Scheduler（asyncio）、OCR ThreadPoolExecutor、知识库 worker + reaper（asyncio + `to_thread`）、启动恢复（`recover_interrupted`）。
- 单实例假设不变；知识库队列本身支持多进程领取，但 SSE / 事件总线仍是进程内。
- 进程内线程池 shutdown 后不可复用；新增后台任务必须自己管理生命周期。

### 8.6 基线测试

- SQLite：**228 passed**（`pytest -m "not postgres"`）。
- Postgres：**62 passed**（需要一次性测试库；`scripts/test.ps1 -Postgres`）。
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
