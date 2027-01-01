# ADR-0004: Artifact 独立版本化，不写入 Conversation

- **状态：** 已接受（Accepted）
- **日期：** 2026-11-22
- **阶段：** Phase 1–5
- **相关：** [DATA_MODEL.md](../DATA_MODEL.md)、[ARCHITECTURE.md](../ARCHITECTURE.md)

## 背景

对话是交流记录，成果是可复用资产。若把成果写进 Conversation，会导致：版本被覆盖、删除聊天即丢成果、无法追溯来源。

## 决策

- Artifact 用 series + version 表达：同一成果的多次生成是同一 series 的不同 version，新版本不覆盖历史。
- Conversation 只记录交流与工具调用，不承载成果正文。
- Artifact 保留 source_execution_id / source_message_id 等追溯字段。
- 导出到 Library 是快照：之后修改或删除 Artifact 不影响已导出的 File。
- 删除 Task 不删除已导出到 Library 的文件。

## 后果

- 前端需要 series/version 概念；成果列表与版本切换是独立入口。
- 追溯字段是最小可信集，运行卡/Diff 等能力后置。
- 导出是复制而非引用，可能产生内容相同的多份 File，但内容寻址会去重。

## 参考

- [DATA_MODEL.md](../DATA_MODEL.md)（Artifact 与导出）
- ARCHITECTURE.md §5 成果链路

## 修订记录（2026-12-17）

- **Phase 9（v0.7.0）补充**：在不破坏“不可变版本链与历史不覆盖”的前提下，补齐交互式画布体验——直接编辑正文保存为新版本（`POST /api/v1/artifact-series/{series_id}/versions`）、选中片段 AI 局部改写（`POST /api/v1/artifacts/{artifact_id}/rewrite`）、版本切换 `current` 指针，以及前端纯算法 LCS 行级 Diff 对比（`frontend/src/utils/diff.ts`）。

## 修订记录（2027-01-01）

- **v0.9.2**：随 [ADR-0022](0022-personal-workspace-focus-and-single-track-chat.md)（迁移 `v2w3x4y5z6a7`）移除 `artifacts.source_execution_id`；新增可空 `artifacts.citations` 引用快照字段，并落地单成果 DOCX / Markdown 导出。
- **v1.0.0**：新增整项目可移植 `.zip` 导出（`backend/app/modules/project/exporter.py`）。
