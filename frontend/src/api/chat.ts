import { ApiError } from './client'
import { createSseParser } from '@/utils/sse'

export interface ChatStreamStart {
  provider: string
  model: string
}

export interface ChatStreamDone {
  message_id: string
  usage: Record<string, number> | null
  task_usage: Record<string, number> | null
  tools_enabled: boolean
  artifacts: string[]
  citations?: Array<{
    file_id: string
    filename: string
    page_no: number
    source_id?: string
    chunk_id?: string
  }>
  citation_status?: 'grounded' | 'partial' | 'missing' | 'not_applicable'
}

export interface ChatToolCall {
  name: string
  arguments: Record<string, unknown>
  display_name?: string | null
  source?: 'builtin' | 'mcp'
  server_name?: string | null
}

export interface ChatToolResult {
  name: string
  ok: boolean
  summary: string
  artifact_id: string | null
  display_name?: string | null
  source?: 'builtin' | 'mcp'
  server_name?: string | null
  approval?: 'auto' | 'approved' | 'rejected' | 'timeout' | null
}

export interface ChatToolApprovalRequest {
  approval_id: string
  name: string
  display_name: string
  server_id: string | null
  server_name: string | null
  raw_tool_name: string
  arguments: Record<string, unknown>
  risk_level: string
  expires_in: number
}

export interface ChatToolApprovalResolved {
  approval_id: string
  name: string
  decision: 'approved' | 'rejected' | 'timeout'
  reason?: string | null
}

/**
 * Normalised chat stream event. Parsing (SSE framing + JSON + field
 * normalisation) lives in `normaliseChatEvent`, so the same logic is reused by
 * the raw fetch client below and by `useChatStream` (and unit tests) without
 * duplicating the protocol.
 */
export type ChatStreamEvent =
  | { type: 'start'; data: ChatStreamStart }
  | { type: 'delta'; text: string }
  | { type: 'thinking' }
  | { type: 'tool_approval_required'; approval: ChatToolApprovalRequest }
  | { type: 'tool_approval_resolved'; resolved: ChatToolApprovalResolved }
  | { type: 'tool_call'; call: ChatToolCall }
  | { type: 'tool_result'; result: ChatToolResult }
  | { type: 'done'; data: ChatStreamDone }
  | { type: 'error'; error: { code: string; message: string } }

export interface ChatStreamHandlers {
  /** Receives every known event. Prefer this over the per-kind callbacks. */
  onEvent?: (event: ChatStreamEvent) => void
  onStart?: (data: ChatStreamStart) => void
  onDelta?: (text: string) => void
  onDone?: (data: ChatStreamDone) => void
  onError?: (error: { code: string; message: string }) => void
  onToolCall?: (data: ChatToolCall) => void
  onToolResult?: (data: ChatToolResult) => void
  onToolApprovalRequired?: (data: ChatToolApprovalRequest) => void
  onToolApprovalResolved?: (data: ChatToolApprovalResolved) => void
  onThinking?: () => void
}

export type ChatMode = 'chat' | 'work'

export interface ChatPayload {
  content: string
  provider?: string
  model?: string
  skill_id?: string
  file_ids?: string[]
  /**
   * Phase 5 H4: chat = no tool calls; work = tools are offered and the model
   * decides whether to use them. Backend defaults to work.
   */
  mode?: ChatMode
  /** Phase 10: optional per-turn MCP connector filter ([] disables external tools). */
  mcp_server_ids?: string[]
}

function asString(value: unknown, fallback = ''): string {
  return value === null || value === undefined ? fallback : String(value)
}

function asNumberRecord(value: unknown): Record<string, number> | null {
  if (!value || typeof value !== 'object') return null
  return value as Record<string, number>
}

function asStringArray(value: unknown): string[] {
  return Array.isArray(value) ? value.map((item) => String(item)) : []
}

/**
 * Map a decoded SSE event name + JSON payload to a typed chat stream event.
 * Unknown event names return null (the UI simply ignores them).
 */
export function normaliseChatEvent(
  event: string,
  data: Record<string, unknown>,
): ChatStreamEvent | null {
  if (event === 'start') {
    return {
      type: 'start',
      data: { provider: asString(data.provider), model: asString(data.model) },
    }
  }
  if (event === 'delta') return { type: 'delta', text: asString(data.text) }
  if (event === 'thinking') return { type: 'thinking' }
  if (event === 'tool_approval_required') {
    return {
      type: 'tool_approval_required',
      approval: {
        approval_id: asString(data.approval_id),
        name: asString(data.name),
        display_name: asString(data.display_name, asString(data.raw_tool_name, asString(data.name))),
        server_id: (data.server_id as string | null) ?? null,
        server_name: (data.server_name as string | null) ?? null,
        raw_tool_name: asString(data.raw_tool_name, asString(data.name)),
        arguments: (data.arguments as Record<string, unknown> | undefined) ?? {},
        risk_level: asString(data.risk_level, 'unknown'),
        expires_in: Number(data.expires_in) || 180,
      },
    }
  }
  if (event === 'tool_approval_resolved') {
    const rawDecision = asString(data.decision)
    const decision =
      rawDecision === 'approved' || rawDecision === 'timeout' ? rawDecision : 'rejected'
    return {
      type: 'tool_approval_resolved',
      resolved: {
        approval_id: asString(data.approval_id),
        name: asString(data.name),
        decision,
        reason: (data.reason as string | null) ?? null,
      },
    }
  }
  if (event === 'tool_call') {
    const call: ChatToolCall = {
      name: asString(data.name),
      arguments: (data.arguments as Record<string, unknown> | undefined) ?? {},
    }
    if (data.display_name) call.display_name = asString(data.display_name)
    if (data.source === 'mcp' || data.source === 'builtin') call.source = data.source
    if (data.server_name) call.server_name = asString(data.server_name)
    return { type: 'tool_call', call }
  }
  if (event === 'tool_result') {
    const result: ChatToolResult = {
      name: asString(data.name),
      ok: Boolean(data.ok),
      summary: asString(data.summary),
      artifact_id: (data.artifact_id as string | null) ?? null,
    }
    if (data.display_name) result.display_name = asString(data.display_name)
    if (data.source === 'mcp' || data.source === 'builtin') result.source = data.source
    if (data.server_name) result.server_name = asString(data.server_name)
    const rawApproval = asString(data.approval)
    if (
      rawApproval === 'auto' ||
      rawApproval === 'approved' ||
      rawApproval === 'rejected' ||
      rawApproval === 'timeout'
    ) {
      result.approval = rawApproval
    }
    return { type: 'tool_result', result }
  }
  if (event === 'done') {
    const citationStatus = asString(data.citation_status)
    const validCitationStatus =
      citationStatus === 'grounded' ||
      citationStatus === 'partial' ||
      citationStatus === 'missing' ||
      citationStatus === 'not_applicable'
        ? citationStatus
        : undefined
    return {
      type: 'done',
      data: {
        message_id: asString(data.message_id),
        usage: asNumberRecord(data.usage),
        task_usage: asNumberRecord(data.task_usage),
        tools_enabled: Boolean(data.tools_enabled),
        artifacts: asStringArray(data.artifacts),
        citations: Array.isArray(data.citations)
          ? data.citations
              .filter(
                (item): item is Record<string, unknown> =>
                  Boolean(item) && typeof item === 'object',
              )
              .map((item) => ({
                file_id: asString(item.file_id),
                filename: asString(item.filename),
                page_no: Number(item.page_no) || 0,
                source_id: asString(item.source_id) || undefined,
                chunk_id: asString(item.chunk_id) || undefined,
              }))
              .filter((item) => item.file_id && item.page_no > 0)
          : [],
        citation_status: validCitationStatus,
      },
    }
  }
  if (event === 'error') {
    return {
      type: 'error',
      error: {
        code: asString(data.code, 'provider_error'),
        message: asString(data.message, '模型调用失败'),
      },
    }
  }
  return null
}

/** Dispatch a typed event to the matching legacy callback (if any). */
export function dispatchChatEvent(
  event: ChatStreamEvent,
  handlers: ChatStreamHandlers,
): void {
  handlers.onEvent?.(event)
  switch (event.type) {
    case 'start':
      handlers.onStart?.(event.data)
      break
    case 'delta':
      handlers.onDelta?.(event.text)
      break
    case 'thinking':
      handlers.onThinking?.()
      break
    case 'tool_approval_required':
      handlers.onToolApprovalRequired?.(event.approval)
      break
    case 'tool_approval_resolved':
      handlers.onToolApprovalResolved?.(event.resolved)
      break
    case 'tool_call':
      handlers.onToolCall?.(event.call)
      break
    case 'tool_result':
      handlers.onToolResult?.(event.result)
      break
    case 'done':
      handlers.onDone?.(event.data)
      break
    case 'error':
      handlers.onError?.(event.error)
      break
  }
}

export interface StreamTaskChatOptions {
  /** Timeout (ms) waiting for initial HTTP response headers. Defaults to 30s. */
  connectTimeoutMs?: number
  /** Timeout (ms) with zero incoming bytes (including heartbeats). Defaults to 120s. */
  idleTimeoutMs?: number
}

const DEFAULT_CONNECT_TIMEOUT_MS = 30_000
const DEFAULT_IDLE_TIMEOUT_MS = 120_000

/**
 * POST a chat message and consume the SSE stream.
 * Throws ApiError for HTTP-level failures (e.g. 422 model_required); model
 * errors that happen mid-stream arrive through handlers.onError instead.
 */
export async function streamTaskChat(
  taskId: string,
  payload: ChatPayload,
  handlers: ChatStreamHandlers,
  signal?: AbortSignal,
  options: StreamTaskChatOptions = {},
): Promise<void> {
  const connectTimeoutMs = options.connectTimeoutMs ?? DEFAULT_CONNECT_TIMEOUT_MS
  const idleTimeoutMs = options.idleTimeoutMs ?? DEFAULT_IDLE_TIMEOUT_MS

  const controller = new AbortController()
  let connectTimedOut = false
  let idleTimedOut = false
  let connectTimer: ReturnType<typeof setTimeout> | null = null
  let idleTimer: ReturnType<typeof setTimeout> | null = null

  const onExternalAbort = () => controller.abort()
  if (signal) {
    if (signal.aborted) controller.abort()
    else signal.addEventListener('abort', onExternalAbort, { once: true })
  }

  function clearConnectTimer(): void {
    if (connectTimer !== null) {
      clearTimeout(connectTimer)
      connectTimer = null
    }
  }

  function clearIdleTimer(): void {
    if (idleTimer !== null) {
      clearTimeout(idleTimer)
      idleTimer = null
    }
  }

  let response: Response
  try {
    if (connectTimeoutMs > 0) {
      connectTimer = setTimeout(() => {
        connectTimedOut = true
        controller.abort()
      }, connectTimeoutMs)
    }

    response = await fetch(
      `/api/v1/tasks/${encodeURIComponent(taskId)}/messages`,
      {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Accept: 'text/event-stream',
        },
        body: JSON.stringify(payload),
        signal: controller.signal,
      },
    )
  } catch (err) {
    clearConnectTimer()
    if (signal) signal.removeEventListener('abort', onExternalAbort)
    if (connectTimedOut) {
      throw new ApiError('连接对话服务超时，请稍后重试', { code: 'timeout', status: 0 })
    }
    if (signal?.aborted) {
      throw new DOMException('The operation was aborted.', 'AbortError')
    }
    throw err
  } finally {
    clearConnectTimer()
  }

  if (!response.ok) {
    if (signal) signal.removeEventListener('abort', onExternalAbort)
    const text = await response.text().catch(() => '')
    let code = 'http_error'
    let message = `请求失败（HTTP ${response.status}）`
    try {
      const parsed = JSON.parse(text) as { error?: { code?: string; message?: string } }
      if (parsed.error) {
        code = parsed.error.code ?? code
        message = parsed.error.message ?? message
      }
    } catch {
      /* keep defaults */
    }
    throw new ApiError(message, { code, status: response.status })
  }

  if (!response.body) {
    if (signal) signal.removeEventListener('abort', onExternalAbort)
    throw new ApiError('当前浏览器不支持流式响应', {
      code: 'stream_unsupported',
      status: 0,
    })
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  const parser = createSseParser()

  function emit(event: string, data: Record<string, unknown>): void {
    const normalised = normaliseChatEvent(event, data)
    if (normalised) dispatchChatEvent(normalised, handlers)
  }

  function resetIdleTimer(): void {
    clearIdleTimer()
    if (idleTimeoutMs > 0) {
      idleTimer = setTimeout(() => {
        idleTimedOut = true
        controller.abort()
        void reader.cancel().catch(() => undefined)
      }, idleTimeoutMs)
    }
  }

  resetIdleTimer()
  try {
    while (true) {
      const { value, done } = await reader.read()
      if (done) break
      // Any incoming bytes (including SSE keepalive comments / thinking heartbeats)
      // confirm the connection is alive and reset the inactivity timer.
      resetIdleTimer()
      for (const item of parser.feed(decoder.decode(value, { stream: true }))) {
        emit(item.event, item.data)
      }
    }
    const trailing = decoder.decode()
    if (trailing) {
      for (const item of parser.feed(trailing)) {
        emit(item.event, item.data)
      }
    }
    for (const item of parser.flush()) emit(item.event, item.data)
  } catch (err) {
    await reader.cancel().catch(() => undefined)
    if (idleTimedOut) {
      throw new ApiError('对话流长时间无响应，连接已断开', {
        code: 'stream_timeout',
        status: 0,
      })
    }
    if (signal?.aborted) {
      throw new DOMException('The operation was aborted.', 'AbortError')
    }
    throw err
  } finally {
    clearIdleTimer()
    if (signal) signal.removeEventListener('abort', onExternalAbort)
    reader.releaseLock()
  }
}
