# ADR-0022: 定位收口为个人轻量工作台并全面单轨化至 Chat

- **状态：** 已接受（Accepted）
- **日期：** 2026-12-22
- **阶段：** v0.9.2（定位收敛与架构减法）
- **相关：** 取代 [ADR-0017](0017-opinionated-core-and-thin-extension-seams.md) 与 [ADR-0002](0002-in-process-scheduler.md)；保留 [ADR-0004](0004-artifact-versioning.md)、[ADR-0011](0011-knowledge-queue.md)、[ADR-0020](0020-mcp-client-and-tool-approval.md)、[ADR-0021](0021-single-loop-streaming-agent.md)

## 背景

在 v0.8.0–v0.9.1 交付后，系统出现了两处明显的架构张力：

1. **定位张力**：ADR-0017 将项目同时定位为“个人工作台”和“供第三方二次开发垂直应用的脚手架基座”，但实际需求始终聚焦于个人本地资料查询与文档交付，重型声明式 Manifest 与插件式 `ArtifactRendererRegistry` 增加了无实际收益的抽象成本；
2. **双轨能力剪刀差**：`v0.9.0` 将 Chat 升级为统一单循环流式多工具 Agent（支持 MCP、RAG 引用、`save_artifact`），而旧 `Execution` 流水线与进程内调度器仍停留在单次推理、零工具、无结构化引用的状态，同时带来了额外的数据库表、状态机、API 与前端维护负担。

## 决策

1. **定位收口为个人轻量 Local-first 资料查询与文档交付工作台**：
   - 冻结原定 Phase 11 的第三方场景包 Manifest 与插件式 `ArtifactRendererRegistry` 平台化路线；
   - 保留已验证有直接价值的 MCP Client（ADR-0020），后续只围绕“轻量部署、可溯源交付（DOCX / PDF 打印）、全局快查与检索质量”演进。

2. **彻底移除独立 `Execution` 模块与进程内调度器，全面单轨化**：
   - 主骨架收敛为 `Workspace → Project → Task → Conversation / Artifact`；
   - 删除 `executions`、`execution_steps`、`execution_file_snapshots` 表、`artifacts.source_execution_id` 外键、`/api/v1/executions` 路由、`execution` 模块与进程内 Scheduler；
   - 所有“查资料 → 调工具 → 出成果”统一走单循环流式工作模式 Chat，并在输入框提供「按 Skill 一键发送」快捷入口；
   - 知识库索引任务队列（ADR-0011，`SKIP LOCKED`）保持不变。

3. **交付溯源闭环**：
   - 在 `artifacts` 表新增可空 `citations` JSON 快照字段，由 `save_artifact` 工具或「消息转存成果」写入服务端校验过的引用数据，独立于聊天记录持久化。

## 后果

- **得到**：大幅降低内核复杂度（少 3 张表、少一套调度器与状态机、少一个冗余工具路径），所有任务均享有流式反馈、MCP 工具调用、人工审批与结构化引用能力；产品与开发资源聚焦于真实自用体验。
- **失去**：不再支持“关闭页面后在后台继续跑多文档单次摘要 Pipeline”的旧 Execution 语义，也不再以第三方 SaaS 二次开发平台为目标。
- **重评估时机**：若未来确有长耗时离线批处理任务需求，应基于已有的 PostgreSQL `SKIP LOCKED` 队列（ADR-0011）统一承载，而非重建第二套内存调度器。

## 参考

- [ADR-0017](0017-opinionated-core-and-thin-extension-seams.md)
- [ADR-0002](0002-in-process-scheduler.md)
- [ADR-0021](0021-single-loop-streaming-agent.md)

## 修订记录（2027-01-01）

- **v0.9.3–v1.0.0**：成果导出 UI 对齐为 DOCX / Markdown（移除浏览器打印 PDF 按钮），新增整项目 `.zip` 可移植导出，并将内置 Skill 升级为 7 套常用工作流。
