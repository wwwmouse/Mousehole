# ADR-0021: 单循环流式 Agent 重构与前端高风险闭环补齐

- **状态：** 已接受（Accepted）
- **日期：** 2026-12-20
- **阶段：** Phase 10 后续（v0.9.0）
- **相关：** ADR-0012、ADR-0017、ADR-0020、`backend/app/modules/model/adapters.py`、`backend/app/modules/conversation/chat_turn.py`、`frontend/src/composables/useChatStream.ts`

## 背景

在 v0.8.2 及之前，对话编排（`chat_turn.py`）采用「非流式 `complete_chat` 工具 pre-pass + 独立 `stream_chat` 终答」的两段式结构，带来四类结构性问题：

1. **首字延迟与重复计费**：`work` 模式下即便模型无需调用工具，也必须先完整等待一次非流式调用结束，再重新发起一次流式调用。
2. **供应商泄漏到编排层**：`chat_turn.py` 内散落 `deepseek` / `<|DSML|>` / `inspect.signature` 等厂商特判与兼容分支，新增 Provider 时需要修改对话主循环。
3. **审计痕迹易失与工具预算缺收口**：后续轮次异常曾触发 `tool_trace.clear()`，可能抹去前几轮已经产生的 `save_artifact` / `run_execution` 等副作用记录；同时工具轮次耗尽时缺少显式的收口提示词，模型可能继续尝试输出工具调用。
4. **前端流式渲染与审批防护缺口**：流式期间过渡文本、工具状态和人工审批卡片分离渲染，审批挂起时刷新或关闭页面缺少 `beforeunload` 提示，且 Markdown 链接（`http`/`https`）无法安全可点击。

同时需要严格控制范围：本阶段不引入数据库迁移、不引入进程池、不构建后台脱离式聊天状态机。

## 决策

1. **统一模型适配器流式事件契约（`model/adapters.py`）**
   - `stream_openai`、`stream_ollama` 及统一入口 `stream` / `model_service.stream_chat` 均支持传入 `tools` 与 `thinking`。
   - 统一流式产出事件类型：`delta`、`reasoning`、`tool_call_delta`、`finish`、`usage`。
   - 将厂商能力判定与工具标记检测下沉至 `model/adapters.py`（通过 `model/service.py` 暴露 `supports_reasoning_history(config)` 与 `contains_tool_markup(text)`）。
   - 保留 `complete_*` 供 Artifact 改写及 DSML 异常文本恢复等非流式场景继续使用。

2. **单循环流式 Agent 编排（`conversation/chat_turn.py`）**
   - `work` 模式改为最多 `MAX_TOOL_ROUNDS` 轮的单循环流式调用，每轮直接调用 `model_service.stream_chat(..., tools=...)`。
   - 编排层禁止出现 `deepseek`、`ollama`、`openai` 厂商名判断与 `inspect.signature` 反射；所有顶层编排函数体控制在 80 行以内，职责按步骤拆分。
   - **80 字符标记缓冲**：检测到可能包含 `<|DSML|>` / `<tool_call` 等原始工具标记时暂缓直出并走非流式干净终答恢复；跨轮次可见文本以 `"\n\n"` 分隔。
   - **工具轮次预算收口**：当所有 `MAX_TOOL_ROUNDS` 轮均产出 `tool_calls` 时，追加 `TOOL_BUDGET_EXHAUSTED_PROMPT` 系统消息并以 `tools=None` 再执行一次最终流式回答。
   - **副作用审计不可擦除**：仅第 1 轮因不支持工具抛出的异常允许降级到无工具路径并标注 `degraded`；后续轮次异常绝不得清空 `tool_trace`，必须完整保留已产生的 `created_artifacts`、`created_executions` 与工具记录。

3. **前端安全外链、交错流式块与审批防误关**
   - Markdown 渲染在 `escapeHtml` 与行内代码保护后、引用替换前，仅放行 `http://` 与 `https://` 外链（`target="_blank" rel="noopener noreferrer"`），拦截 `javascript:` / `data:` / `vbscript:` 及相对路径。
   - `useChatStream` 新增 `streamBlocks`（`text | tool | approval`）与 `hasPendingApproval`，保留 `streamText` 向后兼容；`ChatMessageList` 支持按时间顺序交错渲染过渡文本、工具事件与审批卡片。
   - `ChatPanel` 在 `hasPendingApproval` 为 `true` 时绑定 `window` 的 `beforeunload` 事件提示，卸载或审批结束后立即解绑。

4. **明确非目标（Non-goals）**
   - **零数据库迁移**：保持 Alembic head `u1v2w3x4y5z6` 不变。
   - **不做 Windows `stdio` 常驻进程池**：沿用 ADR-0020 的短生命周期子进程隔离策略。
   - **不做脱离请求的后台 Chat 状态机 / 刷新恢复审批**：刷新保护仅通过前端 `beforeunload` 降低误操作风险，完整断线续传留待后续阶段评估。

## 后果

- **收益**：`work` 模式无工具调用时从 2 次模型请求降为 1 次，首字延迟显著改善；厂商差异收敛在 `model/adapters.py`，编排层可读性与可测性提升；副作用审计链完整；前端流式交互与外链安全补齐，并建立挂载级组件测试基线（`@vue/test-utils` + `happy-dom`）。
- **代价 / 风险**：流式 `tool_call_delta` 分片拼接需覆盖 OpenAI/DeepSeek/Ollama 多格式离线夹具测试；80 字符标记缓冲会对含疑似前缀的回答增加极小首字等待。
- **重评估时机**：若未来需要跨标签页持久化审批挂起、中断后自动续跑对话，或高频 `stdio` 工具延迟成为瓶颈，再另行起草新 ADR。

## 参考

- `backend/app/modules/model/adapters.py`、`backend/app/modules/model/service.py`
- `backend/app/modules/conversation/chat_prompts.py`、`backend/app/modules/conversation/chat_turn.py`
- `frontend/src/utils/markdown.ts`、`frontend/src/composables/useChatStream.ts`、`frontend/src/components/chat/ChatMessageList.vue`、`frontend/src/components/ChatPanel.vue`
- [ADR-0020](0020-mcp-client-and-tool-approval.md)

## 修订记录（2027-01-01）

- **v0.9.2**：随 [ADR-0022](0022-personal-workspace-focus-and-single-track-chat.md) 移除 `Execution` 模块，`run_execution` 工具与 `created_executions` 审计记录同步删除。
- **v0.9.3–v1.0.0**：前端 Markdown 渲染升级为 `markdown-it` + 按需懒加载 KaTeX + `highlight.js`（并在 `v1.0.0` 拦截外部 `<img>` 加载）；后端 `chat_turn` 补充对话历史软 token 预算裁剪与客户端提前断流时的 `aclosing` 清理。
