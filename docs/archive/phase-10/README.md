# Phase 10 归档：v0.8.0「外部连接能力（MCP Client）」

> **状态：** 已交付（2026-12-19），冻结，只读。  
> **上游：** 阶段总览与后续计划见 [`docs/ROADMAP.md`](../../ROADMAP.md)；架构决策见 [ADR-0020](../../adr/0020-mcp-client-and-tool-approval.md)；版本变更见 [`docs/CHANGELOG.md`](../../CHANGELOG.md)。

## 1. 要解决的问题

1. **静态文件孤岛**：截至 `v0.7.0`，所有进入 mousehole 的外部信息仍需手动下载上传或贴公开静态 URL，无法实时引入外部活数据或经人工确认联动外部系统。
2. **薄扩展缝尚未落地**：[ADR-0017](../../adr/0017-opinionated-core-and-thin-extension-seams.md) 定义的三条薄扩展缝尚无实装。
3. **工具注册与提示硬编码**：早期 `conversation/tools.py` 与 `chat_prompts.py` 使用静态硬编码工具清单，`chat_turn.py` 对 `tool_calls` 直接连续执行，无法承接外部工具动态发现与人工审批。

## 2. 采用的手段

### 2.1 零新增依赖标准 MCP Client（`backend/app/modules/mcp/`）
- 基于现有 `httpx` 与 Python 标准库 `asyncio` 直接实现 MCP（`2025-03-26`）JSON-RPC 2.0 客户端（`client.py`）：覆盖 `initialize` / `notifications/initialized` / `tools/list` 分页 / `tools/call`，支持 **Streamable HTTP**（JSON 与 SSE 响应、`Mcp-Session-Id` 会话传递与关闭）及本地 **`stdio`** 子进程短连接（用完即关，防止僵尸进程）。
- 配置与凭证持久化于本机 `data/mcp_config.json`（`config.py`，原子写入、不入 Git，**无数据库表变更**）；自定义 `headers` / `env` 仅掩码对外，更新时留空不覆盖原值，支持显式键清除。
- 内置 5 个常用只读配置模板（`presets.py`：自定义 HTTP、自定义 `stdio`、Fetch、SQLite、Tavily 搜索 HTTP）。
- 错误归一化（`format_mcp_error`）：`stdio` 缺失命令给出明确中文及 Docker 切换 Streamable HTTP 建议；鉴权失败、超时与协议错误显式返回且严格脱敏。

### 2.2 统一 ToolRegistry、保守默认策略与 SSE 人工审批
- 新增 `conversation/tool_registry.py`：合并内置工具与已启用外部 MCP 工具，外部工具安全编码为 `mcp__<server>__<tool>`（限制 `[a-zA-Z0-9_-]` 且长度 ≤ 64 字符，超长/冲突附 SHA-256 哈希）；JSON Schema 自动归一化；系统提示工具菜单动态生成，消除硬编码。
- **保守默认策略**：仅当 MCP 工具元数据显式标注 `readOnlyHint=true` 且非 `destructiveHint=true` 时默认设为 `allow`（直通）；其余（含未标注工具）默认 `ask`（每次审批）；支持用户逐工具覆盖为 `allow / ask / deny`（`deny` 彻底隔离）。
- 新增 `conversation/approvals.py`（进程内 `ApprovalManager`）：当 `chat_turn` 命中 `ask` 工具时发出 `tool_approval_required` SSE 事件并挂起等待（每 2 秒发送 `thinking` 心跳保活）；前端提交 `POST /api/v1/tasks/{task_id}/tool-approvals/{approval_id}` 唤醒原流；超时（默认 180s）或流中止自动拒绝并在 `finally` 中无条件清理内存；跨 Task 审批严格返回 404；参数预览先过脱敏过滤。
- 新增运行参数（`core/config.py`、`.env.example`、`docker-compose*.yml`）：`MCP_TOOL_TIMEOUT_SECONDS`、`MCP_CONNECT_TIMEOUT_SECONDS`、`MCP_APPROVAL_TIMEOUT_SECONDS`、`MCP_TOOL_RESULT_MAX_CHARS`、`MCP_MAX_ACTIVE_TOOLS`。

### 2.3 侧边栏「工具库」与对话流审批卡片（Atelier UI 2.0）
- 侧边栏 `AppShell.vue`、`router/index.ts`、`CommandPalette.vue` 新增 **「工具库（`/tools`）」** 入口（`Plug` 图标、`--tone-teal` 语义色）。
- 新增 `views/ToolsView.vue` 与 `components/mcp/McpServerModal.vue`：高密度双栏主从原型，提供空态模板快填、连接器增删改/启停/测试并发现、错误横幅诊断、按策略筛选的工具清单、参数 Schema 预览以及三段式 **`直通 | 审批 | 禁用`** 开关（支持恢复默认）。
- 新增 `components/chat/ToolApprovalCard.vue` 并改造 `ChatMessageList.vue`、`ChatComposer.vue`、`ChatPanel.vue`、`useChatStream.ts`、`api/chat.ts`、`utils/chat.ts`：专注阅读语域下内嵌琥珀色细边审批卡片（风险标签、连接器与工具名、脱敏参数预览、原始 JSON 折叠、倒计时、批准/拒绝）；输入框工作模式提供轻量 `外部工具` 勾选弹层；思路链完整留痕外部工具来源与审批结果。

## 3. 主要变更文件

- **后端**：`app/modules/mcp/{__init__,schemas,config,presets,client,service}.py`、`app/modules/conversation/{tool_registry,approvals,tools,chat_prompts,schemas,chat_turn}.py`、`app/api/v1/{mcp,chat,router}.py`、`app/core/{config,logging}.py`、`app/main.py`
- **前端**：`src/views/ToolsView.vue`、`src/components/mcp/McpServerModal.vue`、`src/components/chat/ToolApprovalCard.vue`、`src/components/{AppIcon,AppShell,CommandPalette,ChatPanel}.vue`、`src/components/chat/{ChatMessageList,ChatComposer}.vue`、`src/composables/useChatStream.ts`、`src/api/{types,endpoints,chat}.ts`、`src/utils/chat.ts`、`src/router/index.ts`、`src/views/SettingsView.vue`、`package.json`
- **配置与文档**：`.env.example`、`docker-compose.yml`、`docker-compose.dev.yml`、`docs/adr/0020-mcp-client-and-tool-approval.md`、`docs/adr/README.md`、`docs/ROADMAP.md`、`docs/CHANGELOG.md`、`docs/ARCHITECTURE.md`、`docs/DATA_MODEL.md`、`AGENTS.md`

## 4. 验收结果

- **后端测试**：SQLite `pytest tests -q -m "not postgres"` **279 passed**（新增 `test_mcp_config.py`、`test_mcp_registry_and_client.py`、`test_chat_mcp_approval.py`、`test_mcp_protocol_e2e.py` 共 14 条测试，含真实 `stdio` 子进程与本地随机端口 Streamable HTTP/SSE 端到端握手、分页、截断、`isError=True`、批准/拒绝/超时与跨 Task 校验）。
- **前端测试与构建**：`vue-tsc --noEmit` 0 错误、`vitest run` **118 passed**（13 个文件，新增 MCP 审批状态机与标签格式化测试）、`vite build` 通过。

## 5. 非目标

- MCP 的 `Resources / Prompts / Sampling / Roots` 协议扩展。
- 数据库表结构变更与 Alembic 迁移（沿用 `u1v2w3x4y5z6`）。
- 后台异步 `Execution` Pipeline 接入需人工审批的外部写工具。
- 外部工具返回的实时 JSON 自动进入文档 `[S#]` 引用定位体系。
