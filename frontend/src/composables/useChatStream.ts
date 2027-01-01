import { computed, ref } from 'vue'

import {
  streamTaskChat,
  type ChatPayload,
  type ChatStreamDone,
  type ChatStreamEvent,
  type ChatStreamHandlers,
  type ChatStreamStart,
  type ChatToolApprovalRequest,
  type ChatToolResult,
} from '@/api/chat'
import type { TaskUsage } from '@/api/types'
import { errorMessage } from '@/utils/errors'

export type ChatToolStatus = 'running' | 'ok' | 'error'

export interface ChatToolEvent {
  name: string
  status: ChatToolStatus
  summary: string
  displayName?: string | null
  serverName?: string | null
  source?: 'builtin' | 'mcp'
  approval?: 'auto' | 'approved' | 'rejected' | 'timeout' | null
}

export type ChatToolApprovalStatus = 'pending' | 'approved' | 'rejected' | 'timeout'

export interface ChatToolApproval extends ChatToolApprovalRequest {
  status: ChatToolApprovalStatus
  reason?: string | null
  receivedAt: number
}

export type ChatStreamBlock =
  | { kind: 'text'; id: string; text: string }
  | { kind: 'tool'; id: string; toolIndex: number }
  | { kind: 'approval'; id: string; approvalId: string }

/**
 * Everything the UI needs while one assistant turn is streaming.
 * Kept as a plain object so it can be reduced by pure functions in tests.
 */
export interface ChatStreamState {
  thinking: boolean
  streamText: string
  streamBlocks: ChatStreamBlock[]
  toolEvents: ChatToolEvent[]
  approvals: ChatToolApproval[]
  error: string | null
  started: ChatStreamStart | null
  messageId: string | null
  messageUsage: TaskUsage | null
  taskUsage: TaskUsage | null
  artifacts: string[]
  /** A `done` event was received. */
  done: boolean
  /** A stream/protocol error was received (mid-stream error event or HTTP). */
  failed: boolean
}

export type ChatStreamOutcome = 'done' | 'error' | 'aborted'

/** Injected for tests; defaults to the real fetch-based client. */
export type ChatStreamRunner = (
  taskId: string,
  payload: ChatPayload,
  handlers: ChatStreamHandlers,
  signal?: AbortSignal,
) => Promise<void>

export interface UseChatStreamOptions {
  /** Side effects (usage refresh, artifacts, run card…) on a successful turn. */
  onDone?: (data: ChatStreamDone) => void
  runner?: ChatStreamRunner
}

export function createChatStreamState(): ChatStreamState {
  return {
    thinking: false,
    streamText: '',
    streamBlocks: [],
    toolEvents: [],
    approvals: [],
    error: null,
    started: null,
    messageId: null,
    messageUsage: null,
    taskUsage: null,
    artifacts: [],
    done: false,
    failed: false,
  }
}

/** Attach a tool result to the most recent still-running call with that name. */
export function applyToolResult(
  events: readonly ChatToolEvent[],
  result: ChatToolResult,
): ChatToolEvent[] {
  let index = -1
  for (let i = events.length - 1; i >= 0; i -= 1) {
    if (events[i].name === result.name && events[i].status === 'running') {
      index = i
      break
    }
  }
  if (index === -1) return events.map((event) => ({ ...event }))
  return events.map((event, i) => {
    if (i !== index) return { ...event }
    const updated: ChatToolEvent = {
      ...event,
      status: result.ok ? ('ok' as const) : ('error' as const),
      summary: result.summary,
    }
    if (result.display_name !== undefined && result.display_name !== null) {
      updated.displayName = result.display_name
    }
    if (result.server_name !== undefined && result.server_name !== null) {
      updated.serverName = result.server_name
    }
    if (result.source !== undefined) updated.source = result.source
    if (result.approval !== undefined && result.approval !== null) {
      updated.approval = result.approval
    }
    return updated
  })
}

/** Pure state transition for one normalised chat stream event. */
export function reduceChatStream(
  state: ChatStreamState,
  event: ChatStreamEvent,
): ChatStreamState {
  switch (event.type) {
    case 'start':
      return { ...state, started: event.data }
    case 'delta': {
      const blocks = state.streamBlocks
      const last = blocks[blocks.length - 1]
      const nextBlocks: ChatStreamBlock[] =
        last && last.kind === 'text'
          ? [...blocks.slice(0, -1), { ...last, text: last.text + event.text }]
          : [...blocks, { kind: 'text', id: `text-${blocks.length}`, text: event.text }]
      return {
        ...state,
        thinking: false,
        streamText: state.streamText + event.text,
        streamBlocks: nextBlocks,
      }
    }
    case 'thinking':
      return { ...state, thinking: true }
    case 'tool_approval_required':
      return {
        ...state,
        thinking: false,
        approvals: [
          ...state.approvals,
          {
            ...event.approval,
            status: 'pending',
            reason: null,
            receivedAt: Date.now(),
          },
        ],
        streamBlocks: [
          ...state.streamBlocks,
          {
            kind: 'approval',
            id: `approval-${event.approval.approval_id}`,
            approvalId: event.approval.approval_id,
          },
        ],
      }
    case 'tool_approval_resolved':
      return {
        ...state,
        approvals: state.approvals.map((item) =>
          item.approval_id === event.resolved.approval_id
            ? { ...item, status: event.resolved.decision, reason: event.resolved.reason ?? null }
            : item,
        ),
      }
    case 'tool_call': {
      const nextCall: ChatToolEvent = {
        name: event.call.name,
        status: 'running',
        summary: '',
      }
      if (event.call.display_name) nextCall.displayName = event.call.display_name
      if (event.call.server_name) nextCall.serverName = event.call.server_name
      if (event.call.source) nextCall.source = event.call.source
      const toolIndex = state.toolEvents.length
      return {
        ...state,
        toolEvents: [...state.toolEvents, nextCall],
        streamBlocks: [
          ...state.streamBlocks,
          { kind: 'tool', id: `tool-${toolIndex}`, toolIndex },
        ],
      }
    }
    case 'tool_result': {
      const hasRunning = state.toolEvents.some(
        (ev) => ev.name === event.result.name && ev.status === 'running',
      )
      if (!hasRunning && (event.result.approval === 'rejected' || event.result.approval === 'timeout')) {
        const toolIndex = state.toolEvents.length
        return {
          ...state,
          toolEvents: [
            ...state.toolEvents,
            {
              name: event.result.name,
              status: 'error',
              summary: event.result.summary,
              displayName: event.result.display_name ?? null,
              serverName: event.result.server_name ?? null,
              source: event.result.source,
              approval: event.result.approval,
            },
          ],
          streamBlocks: [
            ...state.streamBlocks,
            { kind: 'tool', id: `tool-${toolIndex}`, toolIndex },
          ],
        }
      }
      return { ...state, toolEvents: applyToolResult(state.toolEvents, event.result) }
    }
    case 'error':
      return { ...state, thinking: false, failed: true, error: event.error.message }
    case 'done':
      return {
        ...state,
        thinking: false,
        done: true,
        messageId: event.data.message_id || state.messageId,
        messageUsage: event.data.usage,
        taskUsage: event.data.task_usage,
        artifacts: event.data.artifacts,
      }
    default:
      return state
  }
}

/** Clear transient flags once the stream finished (success, error or abort). */
export function finishChatStream(state: ChatStreamState): ChatStreamState {
  return {
    ...state,
    thinking: false,
    approvals: state.approvals.map((item) =>
      item.status === 'pending'
        ? { ...item, status: 'rejected', reason: item.reason ?? '对话流已结束' }
        : item,
    ),
  }
}

export function isAbortError(error: unknown): boolean {
  return (
    typeof error === 'object' &&
    error !== null &&
    'name' in error &&
    (error as { name?: unknown }).name === 'AbortError'
  )
}

/**
 * Chat stream state machine: owns the in-flight refs + elapsed timer and maps
 * `streamTaskChat` events through `reduceChatStream`.
 */
export function useChatStream(options: UseChatStreamOptions = {}) {
  const sending = ref(false)
  const elapsed = ref(0)
  const thinking = ref(false)
  const streamText = ref('')
  const streamBlocks = ref<ChatStreamBlock[]>([])
  const toolEvents = ref<ChatToolEvent[]>([])
  const approvals = ref<ChatToolApproval[]>([])
  const hasPendingApproval = computed(() =>
    approvals.value.some((item) => item.status === 'pending'),
  )
  const error = ref<string | null>(null)
  const started = ref<ChatStreamStart | null>(null)
  const messageId = ref<string | null>(null)
  const messageUsage = ref<TaskUsage | null>(null)
  const taskUsage = ref<TaskUsage | null>(null)
  const artifacts = ref<string[]>([])
  const done = ref(false)
  const failed = ref(false)

  let timer: ReturnType<typeof setInterval> | null = null
  let controller: AbortController | null = null
  let disposed = false

  const runner: ChatStreamRunner = options.runner ?? streamTaskChat

  function snapshot(): ChatStreamState {
    return {
      thinking: thinking.value,
      streamText: streamText.value,
      streamBlocks: streamBlocks.value,
      toolEvents: toolEvents.value,
      approvals: approvals.value,
      error: error.value,
      started: started.value,
      messageId: messageId.value,
      messageUsage: messageUsage.value,
      taskUsage: taskUsage.value,
      artifacts: artifacts.value,
      done: done.value,
      failed: failed.value,
    }
  }

  function writeState(next: ChatStreamState): void {
    if (disposed) return
    thinking.value = next.thinking
    streamText.value = next.streamText
    streamBlocks.value = next.streamBlocks
    toolEvents.value = next.toolEvents
    approvals.value = next.approvals
    error.value = next.error
    started.value = next.started
    messageId.value = next.messageId
    messageUsage.value = next.messageUsage
    taskUsage.value = next.taskUsage
    artifacts.value = next.artifacts
    done.value = next.done
    failed.value = next.failed
  }

  function stopTimer(): void {
    if (timer) {
      clearInterval(timer)
      timer = null
    }
  }

  function startTimer(): void {
    stopTimer()
    timer = setInterval(() => {
      if (disposed) {
        stopTimer()
        return
      }
      elapsed.value += 1
    }, 1000)
  }

  /** Reset to a clean state (called before every send). */
  function begin(): void {
    if (disposed) return
    writeState(createChatStreamState())
    elapsed.value = 0
    sending.value = true
    startTimer()
  }

  /** Show an error without starting a stream (e.g. no model configured). */
  function setError(message: string): void {
    if (disposed) return
    writeState({ ...snapshot(), error: message, failed: true })
  }

  function applyEvent(event: ChatStreamEvent): void {
    if (disposed) return
    writeState(reduceChatStream(snapshot(), event))
    if (event.type === 'done' && !disposed) options.onDone?.(event.data)
  }

  async function run(taskId: string, payload: ChatPayload): Promise<ChatStreamOutcome> {
    if (disposed) return 'aborted'
    if (controller) {
      controller.abort()
      controller = null
    }
    const currentController = new AbortController()
    controller = currentController
    let outcome: ChatStreamOutcome = 'done'
    try {
      await runner(
        taskId,
        payload,
        { onEvent: (event) => applyEvent(event) },
        currentController.signal,
      )
    } catch (err) {
      if (disposed || isAbortError(err)) {
        outcome = 'aborted'
      } else {
        outcome = 'error'
        applyEvent({ type: 'error', error: { code: 'http_error', message: errorMessage(err) } })
      }
    } finally {
      stopTimer()
      if (controller === currentController) {
        controller = null
      }
      if (!disposed) {
        sending.value = false
        writeState(finishChatStream(snapshot()))
      }
    }
    if (disposed) return 'aborted'
    if (outcome === 'done' && failed.value) outcome = 'error'
    return outcome
  }

  function stop(): void {
    controller?.abort()
  }

  function dispose(): void {
    disposed = true
    stopTimer()
    controller?.abort()
    controller = null
  }

  return {
    sending,
    elapsed,
    thinking,
    streamText,
    streamBlocks,
    toolEvents,
    approvals,
    hasPendingApproval,
    error,
    started,
    messageId,
    messageUsage,
    taskUsage,
    artifacts,
    done,
    failed,
    begin,
    setError,
    applyEvent,
    run,
    stop,
    dispose,
  }
}
