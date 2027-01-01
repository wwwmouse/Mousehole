# ADR-0020: 外部连接能力：标准 MCP Client 与工具人工审批边界

- **状态：** 已接受（Accepted）
- **日期：** 2026-12-19
- **阶段：** Phase 10（v0.8.0 · 外部连接能力）
- **相关：** [ADR-0002](0002-in-process-scheduler.md)、[ADR-0017](0017-opinionated-core-and-thin-extension-seams.md)、[AGENTS.md §4.9](../../AGENTS.md)、[ARCHITECTURE.md §1 / §7.3](../ARCHITECTURE.md)

## 背景

至 `v0.7.0`，mousehole 的本地静态文档研究与交付闭环已基本完备，但所有外部信息仍需手动下载上传；同时 [ADR-0017](0017-opinionated-core-and-thin-extension-seams.md) 定义的三条薄扩展缝尚无一条落地。另一方面，早期 `conversation/tools.py` 与 `chat_prompts.py` 使用静态硬编码工具清单，且 `chat_turn.py` 对模型发起的 `tool_calls` 直接连续执行，无法承接外部副作用工具的审批治理。

## 决策

在 `v0.8.0` 落地第一条薄扩展缝——**标准 MCP Client（Tools 子集）**，并作出以下关键取舍：

1. **协议栈与能力范围**：基于现有 `httpx` 与 Python 标准库 `asyncio` 直接实现标准 MCP（`2025-03-26`）JSON-RPC 2.0 Client（覆盖 `initialize` / `notifications/initialized` / `tools/list` 分页 / `tools/call`），支持 **Streamable HTTP**（JSON 与 SSE 响应、`Mcp-Session-Id` 会话传递与关闭）与本地 **`stdio`** 子进程两种传输，**零新增第三方依赖**；本阶段仅接入 **Tools** 能力，暂不做 `Resources / Prompts / Sampling / Roots`，避免在低收益协议边缘上过度投入。
2. **配置持久化（零 DB 迁移）**：MCP Server 配置、工具缓存与逐工具信任策略持久化于本机 `data/mcp_config.json`（与 `data/provider_config.json` 同构，原子写入、不入 Git）。自定义 `headers` / `env` 密钥仅以掩码形式对外返回，更新时留空不覆盖原值；不新增数据库表或 Alembic 迁移，工具调用与审批结论继续记录在 `messages.metadata.tools`。
3. **统一动态注册表与保守默认审批策略**：
   - 将内置任务工具与外部 MCP 工具收口至统一 `ToolRegistry`，系统提示中的工具菜单动态生成，外部工具以 `mcp__<server>__<tool>` 安全编码并限制长度 ≤ 64 字符。
   - 每个外部工具支持三级策略：`allow`（直通）/ `ask`（每次审批）/ `deny`（禁用且对模型彻底隐藏）。
   - **默认保守原则**：仅当 MCP 工具元数据显式标注 `readOnlyHint=true` 且非 `destructiveHint=true` 时默认设为 `allow`；其余（包括未标注元数据的社区工具）一律默认 `ask`。
   - 单轮注入外部工具数量受 `MCP_MAX_ACTIVE_TOOLS` 限制（超出截断并显式记入 `degraded`）；单次调用返回受 `MCP_TOOL_RESULT_MAX_CHARS` 截断并显式提示。
4. **单进程 SSE 审批挂起/恢复模型**：沿用 [ADR-0002](0002-in-process-scheduler.md) 的单进程假设。当 `chat_turn` 命中 `ask` 工具时，通过进程内 `ApprovalManager`（`asyncio.Event`）发出 `tool_approval_required` SSE 事件并挂起（每 2 秒发送 `thinking` 心跳保活）；前端调用 `POST /api/v1/tasks/{task_id}/tool-approvals/{approval_id}` 唤醒执行或拒绝；超时（默认 180s）或流中断自动拒绝并清理内存状态。
5. **运行边界与传输取舍**：
   - 仅采用短连接执行（按需建连、用完即关），杜绝在 Windows 与异步事件循环中遗留僵尸 `stdio` 子进程。
   - Streamable HTTP 校验 `http/https` scheme，允许 `localhost` / `127.0.0.1` / `host.docker.internal` 以适配个人本地 MCP Server。
   - `stdio` 仅限用户在「工具库」页面显式配置，模型无权增删改连接器配置；Docker 容器环境下推荐改用 Streamable HTTP 接入宿主机 MCP Server。
   - 后台异步 `Execution` Pipeline 本版暂不接入需审批的外部写工具，保持确定性流水线不受实时人工交互阻塞。

## 后果

- **得到**：一次接入复用外部 MCP 工具生态，打通“本地权威资料 + 外部实时数据”闭环；侧边栏「工具库」清晰呈现信任边界；工具注册、提示生成与人工审批完整对齐 `AGENTS.md §4.9`。
- **失去**：社区中未填写 `readOnlyHint` 的只读工具首次使用需人工手动批准或切为 `allow`；外部工具返回的实时 JSON 暂不进入文档 `[S#]` 引用定位体系；Docker 精简镜像下不内置外部 `npx`/`uvx` 运行时。
- **重评估时机**：若未来演进为多副本部署（需将 `ApprovalManager` 迁出进程内存）或需要让后台 `Execution` 支持无人值守的外部只读数据拉取，届时另开 ADR 评估。

## 参考

- [`backend/app/modules/mcp/`](../../backend/app/modules/mcp)
- [`backend/app/modules/conversation/tool_registry.py`](../../backend/app/modules/conversation/tool_registry.py)
- [`backend/app/modules/conversation/approvals.py`](../../backend/app/modules/conversation/approvals.py)
- [`frontend/src/views/ToolsView.vue`](../../frontend/src/views/ToolsView.vue)
- [`frontend/src/components/chat/ToolApprovalCard.vue`](../../frontend/src/components/chat/ToolApprovalCard.vue)

## 修订记录（2027-01-01）

- **v0.9.2**：随 [ADR-0022](0022-personal-workspace-focus-and-single-track-chat.md) 移除独立 `Execution` Pipeline，原决策中关于后台 `Execution` 的说明不再适用，外部工具统一归口流式工作模式 Chat。
- **v0.9.3–v1.0.0 安全收紧**：
  - 开放网络工具（`openWorldHint=true`）与非本机远程 Streamable HTTP 连接器默认策略收紧为 `ask`；仅本机、非开放网络且显式标注 `readOnlyHint=true` 与非破坏性的工具默认直通 `allow`（与 `AGENTS.md §4.9` 对齐）。
  - `stdio` 传输新增环境变量白名单过滤、并发 `stderr` 排空与 `4 MiB` 载荷上限（`stdio` 与 HTTP/SSE 均受 `4 MiB` 上限保护）；`data/mcp_config.json` 落盘收紧为 `0600` 权限。
  - 工具实际执行前增加单轮中段实时策略复核（mid-turn live policy re-check），确保对话进行中的策略收紧立即生效。
