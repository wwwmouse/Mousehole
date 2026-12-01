# DATA_MODEL.md — mousehole 数据模型

**文档版本：** v0.5.0（Phase 7 已实现）
**状态：** living（长期维护）  
**最后更新：** 2026-12-01
**定位：** 核心实体、关系、不变量、删除规则与迁移策略。**字段级定义以 `backend/app/modules/*/models.py` 和 `backend/alembic/versions/` 为准**，本文不复制完整字段表。  
**相关文档：** `ARCHITECTURE.md`（模块与流程）、`ROADMAP.md`（阶段规划）、`UI_GUIDE.md`（界面）。

---

## 1. 设计原则

1. **组织与执行分离**：Workspace/Project/Task 组织工作；Execution 记录实际执行。
2. **对话与执行分离**：Conversation 记录交流；Execution 记录工作过程；成果不依赖对话存在。
3. **原始文件与成果分离**：File 是用户资料；Artifact 是独立成果，版本不覆盖历史。
4. **文件只存一份**：存储与引用分离；上传到 Library ≠ 所有 Task 可读。
5. **上下文显式**：可用 ≠ 实际输入；预算在构建时决定，执行记录只记实际使用。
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
| 执行层 | Execution | 一次运行；状态、模型快照、usage、错误 |
| 执行层 | ExecutionStep | 运行步骤（已持久化） |
| 执行层 | ExecutionFileSnapshot | 实际参与的文件、直接/摘要、hash |
| 资源层 | File | 用户资料；全局 Library、Task 临时文件或 Project 私有文件 |
| 资源层 | ProjectFile | Project ↔ File 引用 |
| 资源层 | TaskFileOverride | Task 对继承文件的额外引用/排除 |
| 资源层 | FileProfile | 文档画像：物理属性 + LLM 标签 + 人工修正（1:1 File） |
| 派生层 | FilePage / OcrJob | PDF 页文本与页面准备任务（可重建） |
| 派生层 | FileChunk / ChunkEmbedding / IndexJob | 切片、向量与知识库任务（可重建） |
| 成果层 | ArtifactSeries | 同一类成果的版本系列 |
| 成果层 | Artifact | 独立成果；版本递增、`current` 指针 |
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
    Task ||--o{ Execution : runs
    Execution ||--o{ ExecutionStep : contains
    Execution ||--o{ ExecutionFileSnapshot : snapshots

    Project ||--o{ ProjectFile : has
    File ||--o{ ProjectFile : referenced
    Task ||--o{ TaskFileOverride : adjusts
    File ||--o{ TaskFileOverride : referenced
    Execution ||--o{ ExecutionFileSnapshot : uses
    File ||--o{ ExecutionFileSnapshot : used

    Task ||--o{ ArtifactSeries : produces
    ArtifactSeries ||--o{ Artifact : versions
    Execution o|--o{ Artifact : source
    Message o|--o{ Artifact : source

    Skill ||--o{ SkillFile : has
    File ||--o{ SkillFile : attached
    Task ||--o{ Skill : references
```

> 图只表达核心关系；Phase 5 未新增表，只在 Conversation 上新增一列（见 §5）。
> Phase 6/7 的派生表（file_pages / ocr_jobs / file_chunks / chunk_embeddings / index_jobs）与 file_profiles 都挂在 File 下，图中未展开。
> `Artifact.source_execution_id`、`source_message_id` 均可空，成果独立存在。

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
- 删除文件：先检查引用/快照；有引用时返回 409（先解除引用），临时文件按生命周期清理；项目私有文件在移除关联/删除项目后若无引用则清理；不物理删除仍被历史快照引用的文件。

### 4.4 Execution

- 同一 Task 的 Execution 用 `sequence` 递增（UNIQUE(task_id, sequence)）；重跑新增记录，不覆盖历史。
- 状态：`pending / running / completed / failed / cancelled`；取消 ≠ 失败。
- 模型与参数在创建时快照，之后不重写；`skill_id/skill_name` 为快照字段。
- 文件快照只记录**实际参与**的文件；`usage_mode` 为 `direct / summarized`。
- 应用重启：pending 重新排队，running 标记 failed（不新增 Interrupted 状态）。
- Artifact 保存失败时，Execution 不得标记 completed。

### 4.5 Artifact

- `ArtifactSeries`：同一 Task 下标题唯一；`current_artifact_id` 指向当前版本。
- `Artifact`：`version` 从 1 递增；UNIQUE(series_id, version)；只追加，不原地覆盖。
- `source_type`：`execution / chat / manual`；`source_execution_id`、`source_message_id` 可空。
- 删除单版本：保留其他版本；系列为空时删除系列；删除当前版本时 `current` 回退到最新剩余版本。
- 下载/预览按版本取内容；`content_type` 预留未来类型，`storage_key` 预留文件型成果。
- **导出到 Library**：把 Markdown 内容写成普通 File；不建关联，不改变 Artifact；相同内容复用同一 File；之后删除 Artifact/Task 不影响已导出文件。

### 4.6 Skill

- 全局 Skill Library；名称唯一；描述/指令/System Prompt 可选。
- SkillFile 通过相对路径保存文件夹结构；File 仍只存一份。
- Task 当前按消息引用 Skill；`task_skills` 表保留给未来长期绑定（当前 UI 未启用）。
- Execution 记录 Skill 快照，不随后续修改变化。
- 内置 Skill 由启动时 seed：多文档分析、内容摘要、流程沉淀；缺失时补种，不覆盖用户修改。

### 4.7 删除规则

| 实体 | 规则 |
|---|---|
| Workspace | 不提供物理删除 |
| Project | 归档；删除前检查关联；清理项目私有且无引用的文件 |
| Task | 删除时清理对话/消息、Execution/步骤/快照、Artifact 系列/版本、Task Skill/文件覆盖、Task 临时文件；Project/Library 原文件保留 |
| Conversation | 随 Task 生命周期 |
| File | 软删/引用检查；被引用返回 409 |
| Execution | 随所属 Task 删除；不级联删除 Artifact（Artifact 随 Task 规则处理） |
| Artifact / Series | 单版本删除；当前版本回退；不提供跨 Task 引用，因此无 Artifact 引用冲突 |
| Skill | 删除前解除 Task/SkillFile 关联；历史 Execution 快照保留 |

---

## 5. Phase 5 实装变更（v0.3.0）

### 5.1 `conversations.context_start_sequence`（已实现）

| 字段 | 类型 | 说明 |
|---|---|---|
| context_start_sequence | Integer / Nullable | Chat 只发送 `sequence >=` 该值的消息；NULL 表示不截断 |

- 迁移：`o5p6q7r8s9t0_conversation_context.py`，`down_revision = n4o5p6q7r8s9`，提供 downgrade。
- 清空/恢复接口：`PATCH /api/v1/tasks/{id}/messages/context`，body `{"cleared": bool}`。
- 语义：清空不删除历史；只影响 Chat；Execution Pipeline 不读取该列。

### 5.2 成果 → Library（已实现，无新表）

- 接口：`POST /api/v1/artifacts/{id}/to-library`，返回普通 `FileRead`。
- 内容写入现有 `files` + 内容寻址存储；文件名取成果标题 + `.md`。
- 重复导出相同内容复用同一 File；不新增 `task_artifacts` / `execution_artifact_snapshots`。

### 5.3 `files.owner_project_id`（已实现）

| 字段 | 类型 | 说明 |
|---|---|---|
| owner_project_id | UUID / Nullable | 项目私有文件归属；配合 `is_temporary=true` 使用 |

- 迁移：`p6q7r8s9t0u1_project_private_files.py`，`down_revision = o5p6q7r8s9t0`，提供 downgrade。
- 上传接口：`POST /api/v1/projects/{id}/files/upload`；文件写入项目文件，不出现在 Global Library。
- 语义：项目内 Task 默认继承；移除项目关联或删除项目时，无引用/无快照的私有文件被清理；同名同内容上传按内容寻址复用。
- 兼容：上传到 Library 时，若相同内容已是私有文件，会复用并提升为全局文件。

### 5.4 后置的规划（未实现，勿当成现状）

- `task_artifacts`：Task 持久引用 Artifact 并钉版本。
- `execution_artifact_snapshots`：执行实际使用的 Artifact 快照。
- `executions.context_manifest`：上下文清单（只存 kind/id/name/tokens/usage_mode）。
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

约束：UNIQUE(chunk_id, model)。当前不引入 pgvector；在 PostgreSQL 存 JSON，Python 做余弦召回，适合个人资料规模。物理位置是当前 `DATABASE_URL` 指向的 PostgreSQL 数据库（Docker 开发环境为 `mousehole` 库，`pgdata` 卷持久化）。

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
- Artifact 的引用暂未结构化，留到需要 Diff/导出时再评估。

### 6.7 非目标

- Office 解析/导出、独立重排模型训练、表格版面还原；RAG 本身是 Phase 6 必交，不在非目标内。

---

## 7. 事实源与工程约定

- **字段/约束事实源**：`backend/app/modules/*/models.py`；**变更事实源**：`backend/alembic/versions/`（当前 head `t0u1v2w3x4y5`）。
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
- **结构优先**：真实 Markdown 表格 / 代码 / 公式为原子块，内部不截断；PDF 表格页是启发式文本行，按行切到 900 字，不丢行；
- **人工编号隔离**：人工/QA 切片 `chunk_index >= 1,000,000`，自动切片使用 0..N-1；编辑自动切片时移入人工区间，避免重索引撞唯一索引；
- **重索引只重建自动切片**：删除条件为 `chunk_kind = 'auto' AND is_manual = false`；人工与 QA 永久保留；
- **QA 补丁**：`chunk_kind = 'qa'`，文本为 `Q: ... / A: ...`，参与召回并在 rerank 中加权。

### 8.2 `index_jobs`（队列 + 状态机 + 页级进度，已实现）

| 字段 | 类型 | 说明 |
|---|---|---|
| stage | VARCHAR(20) / NOT NULL | `queued / prepare_pages / normalize / chunk / embed / tag / done / unknown`（CHECK） |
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
- 阶段：`queued → prepare_pages → normalize → chunk → embed → tag → done`；旧数据迁移回填 `done/unknown/queued`；
- 领取：PostgreSQL `SELECT ... FOR UPDATE SKIP LOCKED`；SQLite 条件 UPDATE（仅测试）；
- 回收：`heartbeat_at` 超过 `RAG_JOB_STALE_SECONDS` → 未到上限重排（退避），否则 `worker_lost`；进程重启时所有 running 同样处理；
- 失败/取消：删除本次 auto 切片，人工/QA 保留；失败必须写 `error_code + retry_hint`。

### 8.3 `file_profiles`（文档画像，已实现）

1:1 文件，`file_id` 既是 PK 也是 `FK files(id) ON DELETE CASCADE`。

| 字段 | 类型 | 说明 |
|---|---|---|
| doc_type | VARCHAR(50) / Nullable | `teaching_material / policy / finance / contract / report / notes / paper / other`（CHECK） |
| keywords | JSON / JSONB | 3–8 个关键词 |
| summary | TEXT / Nullable | ≤120 字 |
| language | VARCHAR(20) / Nullable | zh/en/mixed/other |
| page_count / section_count / table_count / word_count / sheet_count | INTEGER | 物理属性，系统计算 |
| meta_status | VARCHAR(20) | `pending / running / completed / failed / skipped`（CHECK） |
| meta_model / meta_error / meta_updated_at | VARCHAR / TEXT / TIMESTAMPTZ | 打标来源与失败原因 |
| user_edited | BOOLEAN | true 时自动打标不覆盖 doc_type/keywords/summary |

规则：物理属性永远由系统计算；打标失败只影响画像，不影响索引；未配置 Provider 时 `meta_status=skipped`；`keywords` 在 PostgreSQL 使用 JSONB，SQLite 使用 JSON（与 ORM `UsageJSON` 变体一致）。

### 8.4 Citation 元数据（无新表）

- `messages.metadata.citations` 增加可选 `heading_path`、`chunk_kind`；RAG 路径仍用 `[S#]`，全文路径兼容 `[文件名 p.N]`；
- 引用由服务端按上下文编号生成并校验，不接受模型自报的 file_id；
- Word/Excel 无真实页码（`page_no = 1`），以 `heading_path` 作为可核对定位。

### 8.5 迁移

- `s9t0u1v2w3x4_knowledge_chunks.py`：file_chunks 结构列 + index_jobs 队列/阶段列（down_revision `r8s9t0u1v2w3`）；
- `t0u1v2w3x4y5_file_profiles.py`：file_profiles 表（down_revision `s9t0u1v2w3x4`，当前 head）；
- 两者均提供 downgrade；Postgres 迁移链、列/约束/索引/FK、JSONB 已由 63 项集成测试覆盖。

### 8.6 生命周期不变量

- 人工/QA 切片不被重索引、OCR 失效或任务失败删除；
- 切片 `page_start` 必须是引用页；跨页内容保留起止页；
- 索引任务状态只能通过 `rag/queue.py` 流转；worker 只处理自己租约内的任务；
- 编辑切片先嵌入成功再落库；失败整体回滚；
- 打标失败不影响索引；人工修改优先于自动打标；
- 事务归属与派生数据规则见 `ARCHITECTURE.md` §8。

### 8.7 非目标

- `pgvector` 或独立向量库；切片版本历史；跨文件全局检索；
- Word/Excel 图片 OCR、`.doc/.xls` 旧格式、Office 导出。
