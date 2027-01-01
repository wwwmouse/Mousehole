# ADR-0012: 聊天流式用 SSE，不用 WebSocket

- **状态：** 已接受（Accepted）
- **日期：** 2026-11-22
- **阶段：** Phase 2
- **相关：** ARCHITECTURE.md §3.3、ADR-0001

## 背景

聊天需要增量输出与工具调用事件；部署在本地 Docker，前面可能经过简单代理。

## 决策

- 使用 HTTP SSE（text/event-stream），事件包括 start / delta / tool_call / tool_result / done。
- 不使用 WebSocket。
- 上传、取消、普通查询仍走 HTTP。

## 后果

- 单向推送足够；代理/防火墙兼容性好，实现简单。
- 断线需要重连或取消；SSE 连接期间占用一个 HTTP 连接。
- 工具调用事件与文本增量共用一条流，前端按事件类型分发。
- 若未来需要双向实时协作，再评估 WebSocket。

## 参考

- ARCHITECTURE.md §3.3 后端 API、§5 聊天链路

## 修订记录（2027-01-01）

- **v0.8.0–v1.0.0**：SSE 事件集扩展加入 `thinking`（含审批挂起心跳保活）、`tool_approval_required`、`tool_approval_resolved` 与 `error`；前端 SSE 解析兼容 `\r\n` 分帧并在组件卸载时主动中止未完成连接。
