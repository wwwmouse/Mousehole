# ADR-0004: Artifact 独立版本化，不写入 Conversation

- **状态：** 已接受（Accepted）
- **日期：** 2026-11-22
- **阶段：** Phase 1–5
- **相关：** DATA_MODEL.md §6、ARCHITECTURE.md §5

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

- DATA_MODEL.md §6 Artifact、§7 导出
- ARCHITECTURE.md §5 成果链路
