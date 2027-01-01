# DATA_MODEL.md — mousehole 数据模型

**文档版本：** v1.0.0（Alembic head `w3x4y5z6a7b8`：为 `index_jobs` / `ocr_jobs` 增加活动任务部分唯一索引，并同步整项目导出与内置 Skill 升级）
**状态：** living（长期维护）  
**最后更新：** 2027-01-01
**定位：** 核心实体、关系、不变量、删除规则与迁移策略。**字段级定义以 `backend/app/modules/*/models.py` 和 `backend/alembic/versions/` 为准**，本文不复制完整字段表。  
**相关文档：** `ARCHITECTURE.md`（模块与流程）、`ROADMAP.md`（阶段规划）、`adr/`（决策记录）、`CHANGELOG.md`（版本变更）。

---

## 1. 设计原则

1. **组织与对话/成果分离**：Workspace/Project/Task 组织工作；Conversation 记录交流，Artifact 保存独立成果。
2. **对话与成果分离**：Artifact 不依赖对话存在（`source_message_id` 可空且删除时 `SET NULL`）；新版本不覆盖历史。
3. **原始文件与成果分离**：File 是用户资料；Artifact 是独立成果，版本不覆盖历史。
4. **文件只存一份**：存储与引用分离；上传到 Library ≠ 所有 Task 可读。
5. **上下文显式**：可用 ≠ 实际输入；预算在构建时决定，实际使用情况记录在 `Message.metadata` 中。
6. **增量扩展**：新阶段只加表/列，不改既有关系；所有变更走 Alembic。

通用约定：主键 UUID v4；枚举用 VARCHAR + CHECK；时间 UTC；外键删除规则显式声明。

---

## 2. 核心实体

| 分组 | 实体 | 作用 |
|---|---|---|
| 组织层 | Workspace | 单例工作空间（含 context budget 覆盖） |
| 组织层 | Project | 长期项目，可归档 |
| 组织层 | Task | 工作目标；属于 Project 或 Global |
| 交流层 | Conversation | Task 下的交流记录（与 Task 1:1），含 Chat 上下文边界 |
| 交流层 | Message | 消息；`metadata` JSON 记录引用文件/Skill/工具步骤 |
| 资源层 | File | 用户资料；全局 Library、Task 临时文件或 Project 私有文件 |
| 资源层 | ProjectFile | Project ↔ File 引用 |
| 资源层 | TaskFileOverride | Task 对继承文件的额外引用/排除 |
| 派生层 | FilePage / OcrJob | PDF 页文本与页面准备任务（可重建） |
| 派生层 | FileChunk / ChunkEmbedding / IndexJob | 切片、向量与知识库任务（可重建） |
| 成果层 | ArtifactSeries | 同一类成果的版本系列 |
| 成果层 | Artifact | 独立成果；版本递增、`current` 指针、可空 `citations` 引用快照 |
| 能力层 | Skill / SkillFile | 全局 Skill 库与资料附件 |

详细字段清单：`backend/app/modules/*/models.py`；迁移历史：`backend/alembic/versions/`。

---

## 3. 实体关系（核心）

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

> 图只表达核心关系；旧 Execution 三表（`executions` / `execution_steps` / `execution_file_snapshots`）已于 `v0.9.2`（迁移 `v2w3x4y5z6a7`）按 ADR-0022 移除。
> Phase 6/7 的派生表（`file_pages` / `ocr_jobs` / `file_chunks` / `chunk_embeddings` / `index_jobs`）都挂在 File 下，图中未展开。
> `Artifact.source_message_id` 可空，成果独立存在。

---

## 4. 关键规则（必须由 Service 保证）

### 4.1 工作组织

- 只有一个 Global Workspace；Task 可不建 Project。
- Task 一旦创建，`project_id` 固定，不跨 Project 迁移。
- Project 归档不等于删除；历史 Task/Artifact 保留。

### 4.2 Conversation 与 Message

- Conversation 与 Task 1:1；不引入多 Conversation。
- **Chat 上下文边界**：`Conversation.context_start_sequence` 可空；有值时只有
  `Message.sequence >= context_start_sequence` 的消息进入模型请求。
  - 清空 = 设为当前最大 sequence + 1；
  - 恢复 = 设为 NULL，并按 `CHAT_HISTORY_LIMIT`（默认 80 条）取最近记录；
  - 历史 Message 永不删除、不修改，只影响模型输入。
- Message 的 `metadata` 记录：Skill 与文件清单、预算/截断状态、工具步骤与耗时；**不存完整 Prompt 或文件全文**。

### 4.3 File 与上下文引用

- 上传到 Library 的文件可被多个 Project/Task 引用；Task 只能读取自己可用范围内的文件。
- Project Task 默认继承 Project 文件；`TaskFileOverride` 用于额外引用或排除。
- 临时文件：`is_temporary=true` + `owner_task_id`，只属于某个 Task，不出现在 Library；Chat 只随当前一轮生效。
- 项目私有文件：`is_temporary=true` + `owner_project_id`，不出现在 Global Library，但属于项目文件，项目内 Task 默认继承；同项目 Task 可见，跨项目不可见。
- 删除文件：先检查 `ProjectFile` / `TaskFileOverride` / `SkillFile` 引用；有引用时返回 409（先解除引用），临时文件按生命周期清理；项目私有文件在移除关联/删除项目后若无引用则清理。

### 4.4 Artifact

- `ArtifactSeries`：同一 Task 下标题唯一；`current_artifact_id` 指向当前版本。
- `Artifact`：`version` 从 1 递增；UNIQUE(series_id, version)；只追加，不原地覆盖。
- `source_type`：`chat / manual`（`v2w3x4y5z6a7` 已将历史 `'execution'` 归一化为 `'chat'`）；`source_message_id` 可空（删除消息时 `SET NULL`）。
- `citations`：可空 JSON/JSONB 快照（结构与 `messages.metadata.citations` 一致）；由 `save_artifact` 或消息转存（`from-message`）写入，编辑或 AI 局部改写生成新版本时自动继承当前版本引用。
- 删除单版本：保留其他版本；系列为空时删除系列；删除当前版本时 `current` 回退到最新剩余版本。
- 下载/预览按版本取内容；导出接口（`GET /api/v1/artifacts/{id}/export?format=docx|md`）支持基于 `python-docx` 实时导出 DOCX 与 Markdown，`content_type` 预留未来类型，`storage_key` 预留文件型成果。
- **导出到 Library**：把 Markdown 内容写成普通 File；不建关联，不改变 Artifact；相同内容复用同一 File；之后删除 Artifact/Task 不影响已导出文件。

### 4.5 Skill

- 全局 Skill Library；名称唯一；描述/指令/System Prompt 可选。
- SkillFile 通过相对路径保存文件夹结构；File 仍只存一份。
- Task 当前按消息引用 Skill（支持选中 Skill 后一键切换工作模式发送），单次调用的 Skill 摘要记录于 `Message.metadata`；`task_skills` 表保留给未来长期绑定（当前 UI 未启用）。
- 内置 Skill 由启动时幂等补种（共 7 个：`流程沉淀`、`文档协同撰写`、`结构化汇报与通告`、`长文精华提炼`、`学术论文精读`、`多方案对比评估`、`会议纪要与行动项`）；缺失时补种、不覆盖用户修改，并自动退场未挂载附件的早期 MVP 占位副本。

### 4.6 删除规则

| 实体 | 规则 |
|---|---|
| Workspace | 不提供物理删除 |
| Project | 归档；删除前检查关联；清理项目私有且无引用的文件 |
| Task | 删除时清理对话/消息、Artifact 系列/版本、Task Skill/文件覆盖、Task 临时文件；Project/Library 原文件保留 |
| Conversation | 随 Task 生命周期 |
| File | 软删/引用检查；被引用返回 409 |
| Artifact / Series | 单版本删除；当前版本回退；不提供跨 Task 引用，因此无 Artifact 引用冲突 |
| Skill | 删除前解除 Task/SkillFile 关联 |

---

## 5. Phase 5 实装变更（v0.3.0）

### 5.1 `conversations.context_start_sequence`（已实现）

| 字段 | 类型 | 说明 |
|---|---|---|
| context_start_sequence | Integer / Nullable | Chat 只发送 `sequence >=` 该值的消息；NULL 表示不截断 |

- 迁移：`o5p6q7r8s9t0_conversation_context.py`，`down_revision = n4o5p6q7r8s9`，提供 downgrade。
- 清空/恢复接口：`PATCH /api/v1/tasks/{id}/messages/context`，body `{"cleared": bool}`。
- 语义：清空不删除历史；只影响 Chat。

### 5.2 成果 → Library（已实现，无新表）

- 接口：`POST /api/v1/artifacts/{id}/to-library`，返回普通 `FileRead`。
- 内容写入现有 `files` + 内容寻址存储；文件名取成果标题 + `.md`。
- 重复导出相同内容复用同一 File；不新增 `task_artifacts`。

### 5.3 `files.owner_project_id`（已实现）

| 字段 | 类型 | 说明 |
|---|---|---|
| owner_project_id | UUID / Nullable | 项目私有文件归属；配合 `is_temporary=true` 使用 |

- 迁移：`p6q7r8s9t0u1_project_private_files.py`，`down_revision = o5p6q7r8s9t0`，提供 downgrade。
- 上传接口：`POST /api/v1/projects/{id}/files/upload`；文件写入项目文件，不出现在 Global Library。
- 语义：项目内 Task 默认继承；移除项目关联或删除项目时，无引用的私有文件被清理；同名同内容上传按内容寻址复用。
- 兼容：上传到 Library 时，若相同内容已是私有文件，会复用并提升为全局文件。

### 5.4 后置的规划（未实现，勿当成现状）

- `task_artifacts`：Task 持久引用 Artifact 并钉版本。
- `prompt_templates`：Prompt 模板表（当前用 Skill 替代）。
- `conversations.context_reset_at`：原时间戳方案，未采用；实际用 `context_start_sequence`。

### 5.5 迁移约定

- 全部增量；每个迁移提供 downgrade；升级前备份。
- 检索索引的具体实现不在数据模型层绑定；按实现阶段评估。

---

## 6. Phase 6 增量（OCR/Citation 已实现，RAG 已实现基础链路）

### 6.1 `file_pages`（页级文本，已实现）

| 字段 | 类型 | 说明 |
|---|---|---|
| id | UUID PK | 主键 |
| file_id | UUID FK files（CASCADE） | 所属文件 |
| page_no | Integer | 页码，从 1 开始 |
| text | Text | 该页提取/OCR 文本 |
| text_source | VARCHAR | `native` / `ocr` |
| confidence | Float / Nullable | 当前 Qwen3-VL 未提供校准置信度，通常为 null |
| created_at | DateTime | 生成时间 |

约束：UNIQUE(file_id, page_no)；删除 File 时级联清理；原文仍只存一份，页文本是派生数据。单页 OCR 失败不写该页，任务通过 `failed_pages`/warning 显式记录。

### 6.2 `ocr_jobs`（页面准备任务，已实现）

| 字段 | 类型 | 说明 |
|---|---|---|
| id | UUID PK | 主键 |
| file_id | UUID FK files（CASCADE） | 被处理的 PDF |
| status | VARCHAR | `pending / running / completed / failed / cancelled` |
| route | VARCHAR | `text / ocr / mixed` |
| total_pages / processed_pages | Integer | 进度 |
| image_coverage | Float | 全文档面积加权覆盖率 |
| error | Text / Nullable | 失败原因或页级警告 |
| created_at / started_at / completed_at | DateTime | 时间线 |

规则：同一文件同一时刻只允许一个运行中的任务；失败可重试；不阻塞上传与 Chat；全部 OCR 页失败且无文本页时任务 failed。

### 6.3 `file_chunks`（检索分片，已实现）

| 字段 | 类型 | 说明 |
|---|---|---|
| id | UUID PK | 主键 |
| file_id | UUID FK files（CASCADE） | 来源文件 |
| chunk_index | Integer | 文件内顺序，唯一 |
| page_start / page_end | Integer | 起止页，供 citation |
| text | Text | 分片文本 |
| char_count | Integer | 字符数 |
| content_hash | VARCHAR(64) | 文本 SHA-256，用于去重/重索引 |
| created_at | DateTime | 生成时间 |

约束：UNIQUE(file_id, chunk_index)；删除 File 时级联清理 chunks。

### 6.4 `chunk_embeddings`（向量，已实现）

| 字段 | 类型 | 说明 |
|---|---|---|
| id | UUID PK | 主键 |
| chunk_id | UUID FK file_chunks（CASCADE） | 所属分片 |
| model | VARCHAR(100) | 例如 `bge-m3` |
| dimensions | Integer | 向量维度 |
| vector | JSON | 浮点数组 |
| created_at | DateTime | 生成时间 |

约束：UNIQUE(chunk_id, model)。当前不引入 pgvector；在 PostgreSQL 存 JSON，Python 做余弦召回，适合个人资料规模。召回为向量 + 词法混合（词法在应用层计算，无新表/列），详见 ARCHITECTURE §5.2.3。物理位置是当前 `DATABASE_URL` 指向的 PostgreSQL 数据库（Docker 开发环境为 `mousehole` 库，`pgdata` 卷持久化）。

### 6.5 `index_jobs`（索引任务，已实现）

| 字段 | 类型 | 说明 |
|---|---|---|
| id | UUID PK | 主键 |
| file_id | UUID FK files（CASCADE） | 被索引文件 |
| status | VARCHAR | `pending / running / completed / failed` |
| embedding_model | VARCHAR(100) | 本次使用的 embedding 模型 |
| total_chunks / processed_chunks | Integer | 进度 |
| error | Text / Nullable | 失败原因 |
| created_at / started_at / completed_at | DateTime | 时间线 |

规则：同一文件同一时刻只允许一个运行中的索引任务；失败显式落库；索引失败会清理本次半成品 chunks。

### 6.6 Citation（先不建独立表）

- Chat 回答的引用存 `messages.metadata.citations`：
  `[{source_id, file_id, filename, page_no, chunk_id}]`。
- RAG 路径使用 `[S1]` 编号；全文路径仍兼容 `[文件名 p.N]`。
- 引用由服务端根据上下文编号生成并校验，不接受模型自报的 file_id 作为事实源。
- Artifact 的引用快照已于 `v0.9.2` 落地为 `artifacts.citations` 可空 JSON/JSONB 列（结构与 `messages.metadata.citations` 一致，见 §8.4）。

### 6.7 非目标

- Office 解析/导出、独立重排模型训练、表格版面还原；RAG 本身是 Phase 6 必交，不在非目标内。

---

## 7. 事实源与工程约定

- **字段/约束事实源**：`backend/app/modules/*/models.py`；**变更事实源**：`backend/alembic/versions/`（当前 head `w3x4y5z6a7b8`）。
- 本文只维护：实体关系、业务不变量、删除规则、迁移策略、当前阶段实装变更。

---

## 8. Phase 7 增量（v0.5.0）

### 8.1 `file_chunks`（结构 + 人工标记，已实现）

| 字段 | 类型 | 说明 |
|---|---|---|
| heading_path | VARCHAR(512) / Nullable | 章节路径，例如「学生手册 > 第一章 总则」；非分页文档的定位依据 |
| block_type | VARCHAR(20) / NOT NULL | `paragraph / list / table / code / math / table_page / mixed`（CHECK） |
| chunk_kind | VARCHAR(20) / NOT NULL | `auto / manual / qa`（CHECK） |
| is_manual | BOOLEAN / NOT NULL | 是否被人工编辑或新增 |
| updated_at | TIMESTAMPTZ / NOT NULL | 编辑时间 |

约束与索引：保留 `UNIQUE(file_id, chunk_index)`；新增 `ck_file_chunks_file_chunk_block_type_valid`、`ck_file_chunks_file_chunk_kind_valid`、`ix_file_chunks_file_id_kind`。

规则：

- **切片不跨页**：`page_start/page_end` 同页（PDF 代码块等跨页原子块除外），保证 citation 页码正确；
- **结构优先**：真实 Markdown 表格 / 代码 / 公式为原子块，内部不截断；PDF 表格页是启发式文本行，按行切到 900 字，不丢行；分块出口将 `blockquote` 等非持久化块类型归一化为 `paragraph` 以满足 CHECK 约束；
- **人工编号隔离**：人工/QA 切片 `chunk_index >= 1,000,000`，自动切片使用 0..N-1；编辑自动切片时移入人工区间，避免重索引撞唯一索引；
- **重索引只重建自动切片**：删除条件为 `chunk_kind = 'auto' AND is_manual = false`；人工与 QA 永久保留；
- **QA 补丁**：`chunk_kind = 'qa'`，文本为 `Q: ... / A: ...`，参与召回并在 rerank 中加权。

### 8.2 `index_jobs`（队列 + 状态机 + 页级进度，已实现）

| 字段 | 类型 | 说明 |
|---|---|---|
| stage | VARCHAR(20) / NOT NULL | `queued / prepare_pages / normalize / chunk / embed / done / unknown`（CHECK） |
| attempts / max_attempts | INTEGER | 已尝试次数 / 上限（默认 3） |
| locked_by / locked_at | VARCHAR(64) / TIMESTAMPTZ | worker 租约 |
| heartbeat_at | TIMESTAMPTZ | 处理期间持续更新；失联回收依据 |
| next_run_at | TIMESTAMPTZ / NOT NULL | 下次可领取时间（重试退避） |
| total_pages / processed_pages | INTEGER | 页级进度 |
| native_pages / ocr_pages / failed_pages | INTEGER | 文本层 / OCR / 失败页数（完成后统一展示） |
| current_page / current_route | INTEGER / VARCHAR(10) | 当前页与分流策略（text/ocr） |
| cancel_requested | BOOLEAN | 协作式取消标记 |
| error_code / retryable / retry_hint | VARCHAR / BOOLEAN / VARCHAR(200) | 失败码、是否可重试、中文重试建议 |

状态与阶段：

- 状态：`pending → running → completed / failed / cancelled`；取消 ≠ 失败；
- 阶段：`queued → prepare_pages → normalize → chunk → embed → done`；旧数据迁移回填 `done/unknown/queued`；
- 领取：PostgreSQL `SELECT ... FOR UPDATE SKIP LOCKED`；SQLite 条件 UPDATE（仅测试）；
- 回收：`heartbeat_at` 超过 `RAG_JOB_STALE_SECONDS` → 未到上限重排（退避），否则 `worker_lost`；进程重启时所有 running 同样处理；
- 失败/取消：删除本次 auto 切片，人工/QA 保留；失败必须写 `error_code + retry_hint`。

### 8.3 Citation 元数据（无新表）

- `messages.metadata.citations` 增加可选 `heading_path`、`chunk_kind`；RAG 召回路径与小文档已索引全量切片路径（`full_chunks`）统一使用 `[S#]`，未索引全文路径兼容 `[文件名 p.N]`；
- 全局默认对话模型（`default_model`）持久化于本机 `data/provider_config.json`，Embedding/OCR 运行时热配置持久化于本机 `data/runtime_services.json`，MCP 外部连接器配置与逐工具信任策略持久化于本机 `data/mcp_config.json`（密钥文件写入时在 POSIX 下执行 `chmod 0600`），均不新增数据库表；外部工具调用与人工审批结果记录于 `messages.metadata.tools`（`source / server_name / display_name / approval`）；`artifacts.citations` 复用与 `messages.metadata.citations` 相同的引用快照结构。
- 引用由服务端按上下文编号生成并校验，不接受模型自报的 file_id；
- Word/Excel 无真实页码（`page_no = 1`），以 `heading_path` 作为可核对定位。

### 8.4 迁移

- `s9t0u1v2w3x4_knowledge_chunks.py`：file_chunks 结构列 + index_jobs 队列/阶段列（down_revision `r8s9t0u1v2w3`）；
- `t0u1v2w3x4y5_file_profiles.py`：曾新增 file_profiles（已被下一迁移移除，保留历史）；
- `u1v2w3x4y5z6_drop_file_profiles.py`：删除 file_profiles，并把 index_jobs 阶段约束收敛为不含 `tag`（down_revision `t0u1v2w3x4y5`）；
- `v2w3x4y5z6a7_v092_drop_execution_add_artifact_citations.py`：`artifacts` 新增可空 `citations` JSON/JSONB 快照、归一化历史 `source_type='execution' → 'chat'`、移除 `artifacts.source_execution_id` 及 `execution_file_snapshots` / `execution_steps` / `executions` 三表（down_revision `u1v2w3x4y5z6`）；
- `w3x4y5z6a7b8_v094_active_job_unique_indexes.py`：为 `index_jobs(file_id)` 与 `ocr_jobs(file_id)` 新增 `WHERE status IN ('pending', 'running')` 部分唯一索引（`uq_index_jobs_active_file` / `uq_ocr_jobs_active_file`），从数据库层根治同文件并发入队撞车（当前 head，down_revision `v2w3x4y5z6a7`）；
- 均提供可逆 downgrade，由 `tests/test_postgres_migrations.py` 在 PostgreSQL 实库覆盖迁移链与约束。

### 8.5 生命周期不变量

- 人工/QA 切片不被重索引、OCR 失效或任务失败删除；
- 切片 `page_start` 必须是引用页；跨页内容保留起止页；
- 索引任务状态只能通过 `rag/queue.py` 流转；worker 只处理自己租约内的任务；
- 编辑切片先嵌入成功再落库；失败整体回滚；
- 事务归属与派生数据规则见 `ARCHITECTURE.md` §8。

### 8.6 非目标与规模红线

- `pgvector` 或独立向量库（单库切片 > 20,000 条或检索 P95 > 800ms 时再评估）；切片版本历史；
- Word/Excel 图片 OCR、`.doc/.xls` 旧格式。
