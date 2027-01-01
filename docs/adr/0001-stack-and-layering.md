# ADR-0001: 技术栈与分层

- **状态：** 已接受（Accepted）
- **日期：** 2026-11-22
- **阶段：** Phase 1–4
- **相关：** ARCHITECTURE.md §2–3、AGENTS.md §5

## 背景

单人、本地优先、桌面优先的工作空间，需要同时支撑：文件与多格式解析、对话与流式输出、确定性执行、RAG 检索、成果版本化。范围明确，不需要多用户、多租户或水平扩展。

## 决策

- **前端**：Vue 3 + TypeScript + Vite + Pinia + Vue Router；不引入组件库，统一用 styles/main.css 的设计令牌。
- **后端**：FastAPI + pydantic v2 + SQLAlchemy 2 + Alembic；Python 3.14。
- **存储**：PostgreSQL（表结构以 models.py + alembic 为准）；文件内容寻址存 storage/。
- **流式**：HTTP SSE（见 ADR-0012）。
- **部署**：Docker Compose 三服务（frontend / backend / postgres）。
- **分层**：api → service → repository → infrastructure；模块间只走公开 Service，Infrastructure 不反向依赖业务。
- **边界**：前端不直连数据库或模型供应商，所有业务规则在后端。

## 后果

- 单进程即可跑完整闭环，本地部署成本低。
- 前端无组件库，组件风格靠令牌与约定维持，需要自律。
- 模块边界靠 Service 维持；跨模块直接引用内部实现视为违规。
- 规模上限由单机与 PostgreSQL 决定；需要多副本时再评估（见 ADR-0002 / 0011）。

## 参考

- ARCHITECTURE.md §2 技术边界、§3 仓库结构
- AGENTS.md §5 代码与工程约定

## 修订记录（2027-01-01）

- **v0.9.2**：随 [ADR-0022](0022-personal-workspace-focus-and-single-track-chat.md) 移除独立 `Execution` 模块与进程内调度器，主骨架收敛为 `Workspace → Project → Task → Conversation / Artifact`。
- **v0.9.3–v1.0.0**：前端在保持不引入重型 UI 组件库原则的前提下，引入无样式无障碍原语库 `reka-ui`（替换原生 `<select>` 与 `Modal.vue` 弹窗）及 `markdown-it` + 按需懒加载 KaTeX + `highlight.js` 渲染内核，并建立 OpenAPI 编译期契约校验。
