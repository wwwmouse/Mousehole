# AGENTS.md — mousehole 开发约束

> 本文件约束一切在本仓库工作的 AI Coding Agent（含多 Agent 协作的 Lead 与 Teammate）。
> 优先级：设计文档 > 本文件 > 你的个人习惯。发现冲突先提出，不要自行取舍。

## 1. 项目本质（先记住这一句）

mousehole 是**面向个人用户的 Local-first AI Workspace，同时定位为「强主张内核 + 薄扩展缝」的可扩展工作台基座**（不是聊天壳子，不是自主改代码的 Coding Agent，也不是重型低代码拖拽编排平台；扩展走统一扩展缝，不将垂直业务逻辑硬编码进内核）。
骨架：Workspace → Project → Task → Execution → Artifact；File 提供资料，Conversation 记录交流。
核心闭环：建 Project → 组织资料与上下文 → 建 Task → 流式对话 / 后台执行 → 沉淀独立版本化 Artifact → 跨任务复用。

当前状态：**v0.8.0 已交付**（Phase 10「外部连接能力 · MCP Client」）：在 v0.7.0 基础上落地第一条薄扩展缝——基于现有 `httpx` 与标准库 `asyncio` 的零依赖标准 MCP（`2025-03-26`）Client（Streamable HTTP / `stdio`）、侧边栏「工具库（`/tools`）」与逐工具三级信任策略（`allow / ask / deny`）、统一动态 `ToolRegistry` 以及对话流内嵌人工审批卡片（只读直通、写操作/未标注工具默认审批）。post-MVP 的规划与验收记录在 `docs/ROADMAP.md`；已交付阶段的完整规格归档在 `docs/archive/phase-N/`；难逆决策记 `docs/adr/`；版本变更记 `docs/CHANGELOG.md`。
MVP 期文档（`PRODUCT_SPEC`、`MVP_SPEC`、`TECHNICAL_DECISIONS`、`DEVELOPMENT_PLAN`）已归档冻结在 `docs/archive/mvp/`，只读；`ARCHITECTURE` / `DATA_MODEL` 为技术现状文档，可包含已确认但尚未实现的阶段增量（必须标注"未实现"），阶段交付后回填实装补充。

## 2. 开工前必读（按顺序）

1. `docs/ROADMAP.md`：阶段总览、版本表、后续候选、文档维护约定（最高优先）。
2. `docs/ARCHITECTURE.md`：模块边界、依赖方向、关键流程、扩展点。
3. `docs/DATA_MODEL.md`：实体关系、不变量、删除规则、迁移策略。
4. `docs/adr/README.md`：已确认的架构决策（涉及技术栈/架构/RAG 时必读）。
5. 本文 `AGENTS.md`：工程红线与权限边界。

历史文档：`docs/archive/mvp/`（MVP 只读归档）、`docs/archive/phase-N/`（已交付阶段，冻结）；版本变更：`docs/CHANGELOG.md`。

> 文档版本跟随最近交付阶段：当前为 `v0.8.0`；living 文档已按 Phase 10 交付回填。

只做当前 Phase 的事。不属于本 Phase 的"顺手改进"一律不做，最多记入待办。

## 3. 不可自行决定（先提案，等用户确认）

- 更换既定技术栈（Vue 3 / FastAPI / PostgreSQL / SSE / 进程内 Scheduler）；
- 修改核心实体、字段、关系或状态枚举；
- 调整模块职责、依赖方向、分层规则；
- 扩大或缩小当前阶段的范围；
- 引入大型依赖或新基础设施（消息队列、缓存、向量库、组件库、ORM 变更等）；
- 执行 `git commit` / `push` / 切分支 / 改远程仓库（Git 只读，改动留在工作区）。

## 4. 硬性红线

1. 失败不得伪装成功：解析失败、模型失败、保存失败必须显式失败并留痕。
2. 不得静默跳过文件或错误；不支持的格式必须给明确错误。
3. Conversation 不得承载执行记录或成果；Artifact 独立保存，新版本不覆盖历史。
4. 文件只存一份：存储与引用分离，上传到 Library ≠ 所有 Task 可读。
5. 可用上下文 ≠ 实际输入：禁止无预算地把文件全文拼进 Prompt。
6. 前端不得直连数据库或模型供应商；所有业务规则在后端。
7. API Key、完整文件内容、Prompt 全文不得写入日志；`.env`、`data/`、`storage/` 不入 Git。
8. Execution 状态只能由 Execution Service 修改，前端只读。
9. 模型可调用的工具（含通过 MCP Client 接入的外部工具）必须走统一工具白名单（`ToolRegistry` allowlist）执行，禁止任意文件系统访问、Shell 执行及未经人工确认的外部写操作（外部 MCP 工具仅显式 `readOnlyHint=true` 且非破坏性的默认直通，其余默认走对话内嵌人工审批卡片）；系统提示里的工具说明必须从工具注册表动态生成，不得硬编码。

## 5. 代码与工程约定

- 后端分层：api → service → repository → infrastructure；模块间只走公开 Service，禁止跨模块引用内部实现，禁止 Infrastructure 反向依赖业务。
- 前端：页面组件不写复杂业务；HTTP 统一封装；Pinia 只放跨页共享状态；桌面优先、浅/暗双主题（Alabaster Studio 浅色默认 + Obsidian Slate 暗色）、不做移动端。
- UI 说明：当前为正式版 UI（Atelier UI 2.0），设计系统决策与动效/字体约束见 `docs/adr/0015-atelier-ui-system.md`；设计令牌以 `frontend/src/styles/main.css` 及 `frontend/src` 为唯一事实源，不额外维护厚重 `DESIGN.md`。
- Python 3.14 + pydantic v2 + SQLAlchemy 2.x；所有表结构变化必须走 Alembic 迁移。
- 主键 UUID v4；枚举用 VARCHAR + CHECK 约束；时间统一 UTC。
- 每个模块：类型注解 + 统一异常 + 单元测试；核心规则（文件继承、状态流转、版本号、删除引用检查）必须有测试。
- 多 Agent 并行时按目录划分写权限（例如 `frontend/` 与 `backend/` 由不同成员负责），同一文件不要两人同时修改。

## 6. 每个交付点的必交内容

功能清单 / 主要变更 / DB 迁移 / API 与前端说明 / 测试结果（贴真实输出）/ 未解决问题 / 已知风险 / 人工验收步骤。
未跑通、未验证的功能不得写成"已完成"。

## 7. 验证方式

- 前端：`npm run typecheck`、`npm run test:unit`、`npm run build` 通过，且 `npm run dev` 能打开核心页面。
- 后端：`pytest` 通过；`uvicorn` 可启动；`/api/v1/health` 正常。
- 数据：`alembic upgrade head` 成功；重启后数据仍在。
- 部署：`docker compose up` 可启动（Docker 命令需非沙箱执行）。

## 8. 遇到歧义

设计文档 → 最小实现（不扩范围）→ 在阶段交付说明中记录取舍。
仍不确定就提问，不要猜；不要用代码反向覆盖设计决策。
