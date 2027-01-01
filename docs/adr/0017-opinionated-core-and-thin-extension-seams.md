# ADR-0017: 架构定位：强主张内核 + 薄扩展缝

- **状态：** 已被取代（Superseded by [ADR-0022](0022-personal-workspace-focus-and-single-track-chat.md)）
- **日期：** 2026-12-17
- **阶段：** Phase 9（v0.7.0 · 演进路线收敛）
- **相关：** [ROADMAP.md](../ROADMAP.md)、[ARCHITECTURE.md §1](../ARCHITECTURE.md)、[AGENTS.md §1](../../AGENTS.md)

## 背景

随着 MVP（Phase 1–4）、长文档 RAG/知识库治理（Phase 5–7）与正式版 UI（Phase 8）先后交付，mousehole 面临产品定位的分岔路口。如果定位不清，极易滑向三类相互冲突的演进方向：

1. **自主修改本地代码库的通用 Coding Agent**（类似 Claude Code / Cursor Agent）：需要任意 Shell 与本地文件读写，与本项目的“只读安全资料工作空间”安全底线直接冲突；
2. **重型可视化低代码工作流平台**（类似 Dify / Coze）：引入复杂 DAG 画布与海量节点维护负担，脱离个人桌面知识工作台的简洁主线；
3. **写死某单一垂直领域业务**：把行业强假设硬编码进核心模型与表结构，丧失通用复用性。

## 决策

将 mousehole 的长期产品与架构定位收敛为：**面向个人用户的 Local-first AI Workspace，同时作为「强主张内核 + 薄扩展缝」的可扩展工作台基座（Opinionated AI Workspace Core）**。

1. **强主张内核（默认即完整产品）**
   - 坚守并持续打磨固定主骨架：`Workspace → Project → Task → Execution → Artifact`；资料存储与引用严格分离；上下文显式受预算约束；任何失败或降级显式留痕。
   - **明确非目标**：不做自主改写本地代码库的 Coding Agent（无 Shell、无任意文件系统写），也不做重型拖拽式可视化 DAG 编排器。

2. **三条薄扩展缝承载生态与垂直场景孵化**
   - **外部连接缝（Planning · v0.8.0）**：接入标准 MCP Client（`stdio` / Streamable HTTP），动态发现外部工具并纳入统一白名单（allowlist）；默认只读工具直通引入活数据，有副作用的外部写操作必须经过结构化人工审批卡片。
   - **交付扩展缝（Candidate · v0.9.0）**：在 Markdown 文档之外支持 Typed Artifact（结构化表格、审查清单等），配合前端 `ArtifactRendererRegistry` 扩展点实现多态成果渲染。
   - **场景打包缝（Candidate · v0.9.0）**：将 Skill 升级为声明式场景包（Manifest），以配置驱动输入槽位、系统提示、受控工具白名单与目标成果类型，用薄声明而非改写内核来长出垂直应用场景。

## 后果

- **得到**：清晰的功能准入标尺——任何新需求先核对“是强化主闭环，还是通过薄扩展缝接入”，避免内核膨胀与失焦；既能开箱作为高质量个人研究台自用，也能作为脚手架快速孵化特定领域应用。
- **失去**：主动放弃成为通用编程助手或通用可视化编排平台的市场定位；不提供任意本地 Shell 或无审批外部写能力。
- **重评估时机**：仅当项目明确转型为多租户服务端编排平台或本地研发 IDE 替代品时，才需要推翻本定位决策（届时需新开 ADR 取代本篇）。

## 参考

- [`docs/ROADMAP.md`](../ROADMAP.md)
- [`docs/ARCHITECTURE.md`](../ARCHITECTURE.md)
- [`AGENTS.md`](../../AGENTS.md)

## 修订记录（2026-12-22）

- `v0.9.2` 中 [ADR-0022](0022-personal-workspace-focus-and-single-track-chat.md) 将项目定位收口为面向个人的轻量 Local-first 资料查询与文档交付工作台，移除 `Execution` 流水线并冻结第三方场景包 Manifest 与 `ArtifactRendererRegistry` 平台化路线（保留 MCP Client），本决策已被取代。
