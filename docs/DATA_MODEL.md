# DATA_MODEL.md — mousehole 数据模型

**文档版本：** v1.0.0（Alembic head `w3x4y5z6a7b8`）
**状态：** living（长期维护）  
**最后更新：** 2027-01-01  
**定位：** 当前系统的核心实体、关系、不变量、删除规则、迁移与规模红线。**字段级定义以 `backend/app/modules/*/models.py` 和 `backend/alembic/versions/` 为准**，本文只描述现状，不复制完整字段表。  
**相关文档：** `ARCHITECTURE.md`（模块与流程）、`ROADMAP.md`（阶段规划）、`adr/`（决策记录）、`CHANGELOG.md`（版本变更）。

---

## 1. 设计原则

1. **组织与对话/成果分离**：Workspace / Project / Task 组织工作；Conversation 记录交流，Artifact 保存独立成果。
2. **对话与成果分离**：Artifact 不依赖对话存在（`source_message_id` 可空且删除时 `SET NULL`）；新版本不覆盖历史。
3. **原始文件与成果分离**：File 是用户资料；Artifact 是独立成果，版本不覆盖历史。
4. **文件只存一份**：存储与引用分离；上传到 Library ≠ 所有 Task 可读。
5. **上下文显式**：可用 ≠ 实际输入；预算在构建时决定，实际使用情况记录在 `Message.metadata` 中。
6. **增量扩展**：新变更一律走 Alembic 迁移，且提供可逆 `downgrade`。

通用约定：主键 UUID v4；枚举用 VARCHAR + CHECK 约束；时间统一 UTC；外键删除规则显式声明。

---

## 2. 核心实体总览

| 分组 | 实体 | 作用 | 是否派生 |
|---|---|---|---|
| 组织层 | `Workspace` | 单例工作空间（含 `context_budget_tokens` 覆盖） | 否 |
| 组织层 | `Project` | 长期项目，可归档 | 否 |
| 组织层 | `Task` | 工作目标；属于 Project 或 Global | 否 |
| 交流层 | `Conversation` | Task 下的交流记录（与 Task 1:1），含 `context_start_sequence` 上下文边界 | 否 |
| 交流层 | `Message` | 消息；`metadata` JSON 记录引用文件/Skill/工具步骤/审批/引用来源 | 否 |
| 资源层 | `File` | 用户资料；全局 Library、Project 私有文件或 Task 临时文件 | 否（事实源） |
| 资源层 | `ProjectFile` | Project ↔ File 引用 | 否 |
| 资源层 | `TaskFileOverride` | Task 对继承文件的额外引用或排除 | 否 |
| 成果层 | `ArtifactSeries` | 同一类成果的版本系列（含 `current_artifact_id` 指针） | 否 |
| 成果层 | `Artifact` | 独立成果；版本递增、可空 `citations` 引用快照 | 否（事实源） |
| 能力层 | `Skill` / `SkillFile` / `TaskSkill` | 全局 Skill 库、参考资料附件与任务关联 | 否 |
| 派生层 | `FilePage` / `OcrJob` | PDF 页级文本与页面准备任务 | 是（可重建） |
| 派生层 | `FileChunk` / `ChunkEmbedding` / `IndexJob` | 结构化切片（含人工/QA 补丁）、向量与知识库队列任务 | 是（自动切片可重建，人工/QA 永久保留） |

> 本地运行配置与密钥（全局 `default_model` 与 Provider 密钥存 `data/provider_config.json`，Embedding/OCR 热配置存 `data/runtime_services.json`，MCP 连接器配置与逐工具策略存 `data/mcp_config.json`）保存在本机 `data/` 目录（POSIX 下 `0600`），不入数据库表、不入 Git、不随备份与项目导出泄露。

---

## 3. 核心实体关系

```mermaid
erDiagram
    Workspace ||--o{ Project : contains
    Workspace ||--o{ Task : contains
    Project o|--o{ Task : organizes

    Task ||--|| Conversation : owns
    Conversation ||--o{ Message : contains

    Project ||--o{ ProjectFile : has
    File ||--o{ ProjectFile : referenced
    Task ||--o{ TaskFileOverride : adjusts
    File ||--o{ TaskFileOverride : referenced

    Task ||--o{ ArtifactSeries : produces
    ArtifactSeries ||--o{ Artifact : versions
    Message o|--o{ Artifact : source

    Skill ||--o{ SkillFile : has
    File ||--o{ SkillFile : attached
    Task ||--o{ Skill : references
```

> 派生表（`file_pages` / `ocr_jobs` / `file_chunks` / `chunk_embeddings` / `index_jobs`）均以 `ON DELETE CASCADE` 外键挂在 `files` 下，图中未展开；`Artifact.source_message_id` 可空，成果独立于对话存在。

---

## 4. 核心业务规则与不变量（必须由 Service 保证）

### 4.1 工作组织
- 只有一个 Global Workspace；Task 可不建 Project。
- Task 一旦创建，`project_id` 固定，不跨 Project 迁移。
- Project 归档不等于删除；历史 Task 与 Artifact 保留。

### 4.2 Conversation 与 Message
- Conversation 与 Task 1:1；不引入多 Conversation。
- **Chat 上下文边界（`conversations.context_start_sequence`）**：可空整数；有值时只有 `Message.sequence >= context_start_sequence` 的消息进入模型请求。
  - 清空（`PATCH /api/v1/tasks/{id}/messages/context` `{"cleared": true}`）= 设为当前最大 `sequence + 1`；
  - 恢复（`{"cleared": false}`）= 设为 `NULL`，并按 `CHAT_HISTORY_LIMIT`（默认 80 条）及剩余上下文窗口 Token 软预算裁剪（始终至少保留最近 2 条消息）；
  - 历史 Message 永不删除、不修改，只影响模型输入。
- `Message.metadata` 记录：Skill 与文件清单、预算/截断与降级状态、外部工具步骤与人工审批结果（`source / server_name / display_name / approval`）、服务端校验后的 `citations` 与耗时；**不存完整 Prompt 或文件全文**。

### 4.3 File、私有/临时作用域与引用隔离
- 上传到 Library 的文件按内容寻址只存一份，可被多个 Project / Task / Skill 引用；Task 只能读取自己可用范围内的文件。
- **全局资料库文件**：`status = 'active'`、`is_temporary = false`、`owner_project_id IS NULL`、`owner_task_id IS NULL`。全局资料库快查（`POST /api/v1/rag/search`）严格过滤，绝不泄露已软删除、项目私有或任务临时文件。
- **项目私有文件**：`is_temporary = true` + `owner_project_id`（`POST /api/v1/projects/{id}/files/upload`），不进入 Global Library，项目内 Task 默认继承；移除关联或删除项目后若无引用则清理；上传同内容到 Library 时按内容寻址复用并提升为全局文件。
- **Task 临时文件**：`is_temporary = true` + `owner_task_id`，只随当前一轮对话生效，不进入 Library，轮次结束按生命周期清理。
- **删除检查**：删除 File 前必须检查 `ProjectFile` / `TaskFileOverride` / `SkillFile` 引用；有引用返回 `409 Conflict`。

### 4.4 Artifact 与便携导出
- `ArtifactSeries`：同一 Task 下标题唯一；`current_artifact_id` 指向当前版本。
- `Artifact`：`version` 从 1 递增；`UNIQUE(series_id, version)`；只追加，不原地覆盖历史。
- `source_type`：`chat / manual`；`source_message_id` 可空（删除消息时 `SET NULL`）。
- `citations`：可空 JSON/JSONB 引用快照（结构与 `messages.metadata.citations` 一致）；由 `save_artifact` 工具或消息一键转存（`POST /api/v1/tasks/{id}/artifacts/from-message`）写入，画布编辑或 AI 局部改写生成新版本时自动继承当前版本引用。
- 删除单版本：保留其他版本；删除当前版本时 `current` 回退到最新剩余版本；系列为空时删除系列。
- **导出到 Library**：`POST /api/v1/artifacts/{id}/to-library` 将当前版本 Markdown 写成普通 File（相同内容按内容寻址复用，不建反向关联；之后删除 Artifact/Task 不影响已导出文件）。
- **单成果导出与整项目导出**：
  - `GET /api/v1/artifacts/{id}/export?format=docx|md` 实时导出 `.docx`（`python-docx`）或 `.md`；
  - `GET /api/v1/projects/{id}/export` 导出整项目便携 `.zip`（原文件 + 对话 Markdown + 成果全版本与引用快照 + `citations/index.json` + `manifest.json`，`secrets_included: false`）。

### 4.5 Skill
- 全局 Skill Library；名称唯一；API 侧 `description` / `instruction` / `system_prompt` 可选（库内 `instruction` / `system_prompt` 为非空文本，默认空串）。
- `SkillFile` 通过相对路径保存文件夹结构；File 仍只存一份且受删除引用保护（`409`）。
- Task 当前按消息引用 Skill（支持选中 Skill 一键切换工作模式发送），单次调用的 Skill 摘要记录于 `Message.metadata`；`task_skills` 表保留给未来长期绑定。
- 内置 Skill 由启动时幂等补种（共 7 个：`流程沉淀`、`文档协同撰写`、`结构化汇报与通告`、`长文精华提炼`、`学术论文精读`、`多方案对比评估`、`会议纪要与行动项`）；缺失时补种、不覆盖用户修改，并自动退场未挂载附件的早期 MVP 占位副本。

### 4.6 Citation 元数据（无独立表）
- Chat 回答引用存于 `messages.metadata.citations`，Artifact 引用快照存于 `artifacts.citations`，统一结构：`[{source_id, file_id, filename, page_no, chunk_id?, heading_path?, chunk_kind?}]`。
- RAG 召回、小文档全量切片（`full_chunks`）及 RAG 混用未索引附件补充路径统一使用 `[S#]` 编号，未索引纯全文路径兼容 `[文件名 p.N]`；引用一律由服务端校验，不接受模型自报 `file_id` 作为事实源。
- Word / Excel 无真实页码（`page_no = 1`），以 `heading_path` 作为可核对定位。

### 4.7 删除规则

| 实体 | 规则 |
|---|---|
| `Workspace` | 不提供物理删除 |
| `Project` | 可归档；下有 Task 时拒绝删除（`409`）；删除后清理无引用的项目私有文件 |
| `Task` | 删除时级联清理对话/消息、Artifact 系列/版本、Task Skill/文件覆盖与 Task 临时文件；Project/Library 原文件保留 |
| `Conversation` | 随 Task 生命周期 |
| `File` | 软删 + 引用检查（`ProjectFile` / `TaskFileOverride` / `SkillFile` 任一存在则返回 `409`） |
| `Artifact` / `Series` | 单版本删除；当前版本自动回退；无跨 Task 引用冲突 |
| `Skill` | 删除前先清理 `TaskSkill` 关联并解除 `SkillFile` |

---

## 5. 派生数据模型（OCR 与知识库）

### 5.1 `file_pages` 与 `ocr_jobs`（PDF 页面准备）
- **`file_pages`**：`(id, file_id FK CASCADE, page_no, text, text_source['native'|'ocr'], confidence?, created_at)`，约束 `UNIQUE(file_id, page_no)`。单页 OCR 失败不写该页，由任务显式记录失败页；重新页面准备会使旧 RAG 自动索引失效。
- **`ocr_jobs`**：`(id, file_id FK CASCADE, status, route['text'|'ocr'|'mixed'], total_pages, processed_pages, image_coverage, error?, created_at, started_at, completed_at)`。
  - 状态：`pending / running / completed / failed / cancelled`（CHECK 约束）；重启后残留 running 任务标记 `failed`。
  - 并发唯一性：部分唯一索引 `uq_ocr_jobs_active_file`（`ON ocr_jobs(file_id) WHERE status IN ('pending', 'running')`），数据库层保证同文件至多一个活动任务。

### 5.2 `file_chunks` 与 `chunk_embeddings`（结构化切片与向量）
- **`file_chunks`**：`(id, file_id FK CASCADE, chunk_index, page_start, page_end, text, char_count, content_hash, heading_path?, block_type, chunk_kind, is_manual, created_at, updated_at)`。
  - 约束与索引：`UNIQUE(file_id, chunk_index)`、`ix_file_chunks_file_id_kind`、`block_type IN ('paragraph','list','table','code','math','table_page','mixed')`、`chunk_kind IN ('auto','manual','qa')`。
  - 规则：切片原则上不跨页（跨页原子块保留起止页）；真实 Markdown 表格/代码/公式不内部截断；人工/QA 切片使用 `chunk_index >= 1,000,000` 与自动切片（`0..N-1`）物理隔离，编辑自动切片时迁入人工区间；**重索引、OCR 失效或任务失败只清理 `chunk_kind = 'auto' AND is_manual = false`，人工与 QA 永久保留**；编辑切片先嵌入成功再落库，失败整体回滚。
- **`chunk_embeddings`**：`(id, chunk_id FK CASCADE, model, dimensions, vector JSON, created_at)`，约束 `UNIQUE(chunk_id, model)`。当前直接以 PostgreSQL JSON 存储浮点数组、应用层使用 Python 3.14 `math.sumprod` 余弦召回并与词法通道 RRF 融合，零独立向量库。

### 5.3 `index_jobs`（PostgreSQL 任务队列与状态机）
- 关键列：`status`、`stage`、`embedding_model`、`attempts / max_attempts`、`locked_by / locked_at / heartbeat_at / next_run_at`、`total_chunks / processed_chunks`、`total_pages / processed_pages / native_pages / ocr_pages / failed_pages / current_page / current_route`、`cancel_requested`、`error_code / error / retryable / retry_hint`。
- 状态与阶段：
  - 状态：`pending → running → completed / failed / cancelled`（CHECK 约束；取消 ≠ 失败）；
  - 阶段：`queued → prepare_pages → normalize → chunk → embed → done / unknown`（CHECK 约束）。
- 并发与租约不变量：
  - 入队唯一性：部分唯一索引 `uq_index_jobs_active_file`（`ON index_jobs(file_id) WHERE status IN ('pending', 'running')`），重复并发入队转为 `409 Conflict`；
  - 领取：PostgreSQL 使用 `SELECT ... FOR UPDATE SKIP LOCKED`（SQLite 测试使用条件 `UPDATE`）；
  - 原子租约校验：状态只经 `rag/queue.py` 流转，心跳续约/切阶段/写进度一律执行原子 SQL `UPDATE index_jobs SET ... WHERE id = :id AND status = 'running' AND locked_by = :worker_id` 并校验 `rowcount == 1`；
  - 失联回收：`heartbeat_at` 超 `RAG_JOB_STALE_SECONDS` 或进程重启残留 `running` → 未达上限退避重排，否则标记 `worker_lost`。

---

## 6. 迁移策略与近期关键迁移

- **事实源**：表结构以 `backend/app/modules/*/models.py` 为准；变更历史以 `backend/alembic/versions/` 为准（当前单头 head：**`w3x4y5z6a7b8`**）。
- 全部迁移增量演进且提供可逆 `downgrade`，由 `backend/tests/test_postgres_migrations.py` 在 PostgreSQL 16 实库持续校验迁移升降级往返、索引存在性与零 schema drift。
- 近期关键迁移链：
  - `s9t0u1v2w3x4`：`file_chunks` 结构/人工列 + `index_jobs` 队列/阶段/页级进度列；
  - `t0u1v2w3x4y5` → `u1v2w3x4y5z6`：历史 `file_profiles` 增删与 `index_jobs` 阶段约束收敛；
  - `v2w3x4y5z6a7`：`artifacts` 新增可空 `citations` 快照、归一化历史 `source_type='execution' → 'chat'`、移除 `artifacts.source_execution_id` 及旧 Execution 三表；
  - `w3x4y5z6a7b8`（当前 head）：新增 `uq_index_jobs_active_file` 与 `uq_ocr_jobs_active_file` 活动任务部分唯一索引。

---

## 7. 非目标与规模红线

- **向量规模红线**：坚持 PostgreSQL JSON 向量 + `math.sumprod`；单库切片超过 **20,000 条**或检索端到端 **P95 > 800ms** 时再评估引入 `pgvector`。
- **暂不纳入范围**：Word / Excel 内嵌图片 OCR、遗留 `.doc/.xls` 二进制旧格式、切片版本历史、独立重排模型训练、PDF 复杂排版版面还原；`task_artifacts` 跨任务钉版本引用与独立 `prompt_templates` 表保持后置（未实现）。
