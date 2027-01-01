<script setup lang="ts">
import { nextTick, onBeforeUnmount, ref } from 'vue'

import AppIcon from '@/components/AppIcon.vue'
import LoadingState from '@/components/LoadingState.vue'
import MarkdownText from '@/components/MarkdownText.vue'
import ToolApprovalCard from '@/components/chat/ToolApprovalCard.vue'
import type {
  ChatStreamBlock,
  ChatToolApproval,
  ChatToolEvent,
} from '@/composables/useChatStream'
import type { ChatMessage, Citation, CitationSelection } from '@/api/types'
import { extractCitationSentenceFromMarkdown } from '@/utils/citation'
import {
  approvalLabel,
  chainDuration,
  fileSourceLabel,
  fileStatusHint,
  formatElapsedSeconds,
  messageFiles,
  messageTools,
  toolLabel,
  usageLabel,
} from '@/utils/chat'

const props = defineProps<{
  messages: ChatMessage[]
  loading: boolean
  loadError: string | null
  sending: boolean
  elapsed: number
  thinking: boolean
  streamText: string
  streamBlocks?: ChatStreamBlock[]
  toolEvents: ChatToolEvent[]
  approvals?: ChatToolApproval[]
  resolvingApprovalId?: string | null
  contextDividerIndex: number
}>()

function toolAt(index: number): ChatToolEvent | undefined {
  return props.toolEvents[index]
}

function approvalById(id: string): ChatToolApproval | undefined {
  return props.approvals?.find((item) => item.approval_id === id)
}

const emit = defineEmits<{
  retry: []
  'open-citation': [payload: CitationSelection]
  'notify-info': [message: string]
  'resolve-approval': [approvalId: string, approved: boolean]
  'save-artifact': [message: ChatMessage]
}>()

function onCitationChipClick(message: ChatMessage, citation: Citation): void {
  const quote = extractCitationSentenceFromMarkdown(message.content, citation)
  emit('open-citation', { citation, quote })
}

const listRef = ref<HTMLElement | null>(null)
const highlightedMessageId = ref<string | null>(null)
const copiedMessageId = ref<string | null>(null)
let copyTimer: number | null = null
let highlightTimer: number | null = null
let scrollRaf: number | null = null
let isNearBottom = true
let pendingForceScroll = false

const NEAR_BOTTOM_THRESHOLD_PX = 80

function onScroll(): void {
  const el = listRef.value
  if (!el) return
  const distanceToBottom = el.scrollHeight - el.scrollTop - el.clientHeight
  isNearBottom = distanceToBottom <= NEAR_BOTTOM_THRESHOLD_PX
}

async function copyMessage(message: ChatMessage): Promise<void> {
  if (!message.content) return
  try {
    await navigator.clipboard.writeText(message.content)
    copiedMessageId.value = message.id
    if (copyTimer !== null) window.clearTimeout(copyTimer)
    copyTimer = window.setTimeout(() => {
      copyTimer = null
      if (copiedMessageId.value === message.id) copiedMessageId.value = null
    }, 1600)
  } catch {
    emit('notify-info', '无法访问剪贴板')
  }
}

async function scrollToBottom(force = false): Promise<void> {
  if (!force && !isNearBottom) return
  if (force) {
    isNearBottom = true
    pendingForceScroll = true
  }
  await nextTick()
  if (scrollRaf !== null) return
  const runPin = () => {
    scrollRaf = null
    const shouldForce = pendingForceScroll
    pendingForceScroll = false
    const el = listRef.value
    if (!el) return
    if (shouldForce || isNearBottom) {
      el.scrollTop = el.scrollHeight
    }
  }
  if (typeof window !== 'undefined' && typeof window.requestAnimationFrame === 'function') {
    scrollRaf = window.requestAnimationFrame(runPin)
  } else {
    runPin()
  }
}

async function scrollToMessage(messageId: string): Promise<void> {
  await nextTick()
  const el = listRef.value?.querySelector<HTMLElement>(
    '[data-message-id="' + messageId + '"]',
  )
  if (!el) {
    emit('notify-info', '原消息不在当前对话窗口中')
    return
  }
  el.scrollIntoView({ block: 'center', behavior: 'smooth' })
  highlightedMessageId.value = messageId
  if (highlightTimer !== null) window.clearTimeout(highlightTimer)
  highlightTimer = window.setTimeout(() => {
    highlightTimer = null
    if (highlightedMessageId.value === messageId) highlightedMessageId.value = null
  }, 2600)
}

onBeforeUnmount(() => {
  if (copyTimer !== null) {
    window.clearTimeout(copyTimer)
    copyTimer = null
  }
  if (highlightTimer !== null) {
    window.clearTimeout(highlightTimer)
    highlightTimer = null
  }
  if (scrollRaf !== null) {
    window.cancelAnimationFrame(scrollRaf)
    scrollRaf = null
  }
})

defineExpose({
  scrollToBottom,
  scrollToMessage,
})
</script>

<template>
  <div ref="listRef" class="chat-thread" @scroll.passive="onScroll">
    <LoadingState v-if="loading" compact label="正在加载对话…" />

    <div v-else-if="loadError" class="panel panel--error">
      <AppIcon name="alert" :size="16" />
      <div>
        <p class="panel--error__title">对话加载失败</p>
        <p class="panel--error__desc">{{ loadError }}</p>
      </div>
      <button type="button" class="btn btn--ghost btn--sm" @click="emit('retry')">重试</button>
    </div>

    <div v-else-if="messages.length === 0 && !sending" class="chat-empty">
      <AppIcon name="sparkles" :size="22" />
      <p class="chat-empty__title">开始对话</p>
      <p class="chat-empty__desc">
        直接提问，或让 AI 检索当前任务资料、调用受控工具、生成带引用的成果。
      </p>
    </div>

    <div v-else class="chat-messages">
      <template v-for="(message, index) in messages" :key="message.id">
        <div
          v-if="index === contextDividerIndex"
          class="chat-context-divider"
          role="separator"
        >
          <span>上下文已清空：以上消息模型无法读取</span>
        </div>
        <article
          class="chat-message"
          :class="[
            `chat-message--${message.role}`,
            { 'chat-message--highlight': highlightedMessageId === message.id },
          ]"
          :data-message-id="message.id"
        >
          <details
            v-if="message.role === 'assistant' && message.metadata"
            class="thought-chain"
          >
            <summary class="thought-chain__summary">
              <AppIcon name="sparkles" :size="11" />
              思路链
              <span v-if="messageTools(message).length">
                · {{ messageTools(message).length }} 步
              </span>
              <span v-if="chainDuration(message)"> · {{ chainDuration(message) }}</span>
            </summary>
            <ol v-if="messageTools(message).length" class="thought-chain__list">
              <li
                v-for="(tool, toolIndex) in messageTools(message)"
                :key="toolIndex"
                class="thought-chain__item"
              >
                <span
                  class="thought-chain__dot"
                  :class="tool.ok ? 'thought-chain__dot--ok' : 'thought-chain__dot--fail'"
                />
                <span>{{ toolLabel(tool.name, tool.display_name, tool.server_name) }}</span>
                <span v-if="approvalLabel(tool.approval)" class="thought-chain__approval">
                  {{ approvalLabel(tool.approval) }}
                </span>
                <span v-if="tool.summary" class="thought-chain__detail">{{ tool.summary }}</span>
              </li>
            </ol>
            <p v-else class="thought-chain__direct">直接回答，未调用工具。</p>
          </details>

          <header class="chat-message__head">
            <span class="chat-message__role">{{ message.role === 'user' ? 'You' : 'Assistant' }}</span>
            <div class="chat-message__head-right">
              <button
                v-if="message.role === 'assistant' && message.content"
                type="button"
                class="chat-message__copy"
                aria-label="存为成果"
                title="将此回答（含引用快照）存为独立版本化成果"
                @click="emit('save-artifact', message)"
              >
                <AppIcon name="file" :size="12" />
                <span>存为成果</span>
              </button>
              <button
                v-if="message.role === 'assistant' && message.content"
                type="button"
                class="chat-message__copy"
                :class="{ 'chat-message__copy--copied': copiedMessageId === message.id }"
                :aria-label="copiedMessageId === message.id ? '已复制回答' : '复制回答'"
                @click="copyMessage(message)"
              >
                <AppIcon :name="copiedMessageId === message.id ? 'check' : 'copy'" :size="12" />
                <span>{{ copiedMessageId === message.id ? '已复制' : '复制' }}</span>
              </button>
              <span v-if="usageLabel(message.usage)" class="chat-message__usage">
                {{ usageLabel(message.usage) }}
              </span>
            </div>
          </header>
          <div
            v-if="
              message.role === 'user' &&
              (message.metadata?.skill || messageFiles(message).length)
            "
            class="message-attachments"
          >
            <span v-if="message.metadata?.skill" class="chip chip--skill">
              <AppIcon name="sparkles" :size="11" />
              {{ message.metadata.skill.name }}
            </span>
            <span
              v-for="file in messageFiles(message)"
              :key="file.filename"
              class="chip chip--file"
              :title="`${fileSourceLabel(file.source)}${fileStatusHint(file.status)}`"
            >
              <AppIcon name="file" :size="11" />
              {{ file.filename }}
              <span class="chip__hint">{{ fileSourceLabel(file.source) }}</span>
            </span>
          </div>

          <div class="chat-message__body">
            <MarkdownText
              v-if="message.role === 'assistant'"
              :text="message.content"
              :citations="message.metadata?.citations"
              @open-citation="emit('open-citation', $event)"
            />
            <p v-else class="chat-message__text">{{ message.content }}</p>
          </div>
          <div
            v-if="message.role === 'assistant' && message.metadata?.citations?.length"
            class="message-citations"
          >
            <span class="message-citations__label">来源</span>
            <button
              v-for="(citation, citeIndex) in message.metadata.citations"
              :key="`${citation.file_id}-${citation.page_no}-${citeIndex}`"
              type="button"
              class="chip chip--citation"
              :title="`打开 ${citation.filename} 第 ${citation.page_no} 页${citation.heading_path ? ' · ' + citation.heading_path : ''}`"
              @click="onCitationChipClick(message, citation)"
            >
              {{ citation.source_id ? `[${citation.source_id}] ` : '' }}{{ citation.filename }} p.{{ citation.page_no }}
            </button>
          </div>
          <div
            v-if="
              message.role === 'assistant' &&
              (message.metadata?.citation_status === 'missing' ||
                message.metadata?.citation_status === 'partial')
            "
            class="message-citation-warning"
          >
            <AppIcon name="alert" :size="12" />
            <span v-if="message.metadata.citation_status === 'missing'">
              未找到可核验的资料引用，回答可能没有依据，请谨慎使用。
            </span>
            <span v-else>
              部分引用无法核验，请点击来源确认。
            </span>
          </div>
        </article>
      </template>

      <div
        v-if="contextDividerIndex === messages.length"
        class="chat-context-divider"
        role="separator"
      >
        <span>上下文已清空：以上消息模型无法读取，之后的新对话才会进入模型</span>
      </div>

      <article v-if="sending" class="chat-message chat-message--assistant">
        <header class="chat-message__head">
          <span class="chat-message__role">Assistant</span>
          <span class="chat-message__usage">{{ formatElapsedSeconds(elapsed) }}</span>
          <span class="spinner spinner--sm" aria-hidden="true" />
        </header>
        <template v-if="streamBlocks?.length">
          <div class="stream-blocks">
            <template v-for="block in streamBlocks" :key="block.id">
              <div v-if="block.kind === 'text'" class="chat-message__body">
                <MarkdownText :text="block.text" />
              </div>
              <div v-else-if="block.kind === 'tool' && toolAt(block.toolIndex)" class="stream-tool-row">
                <span
                  class="tool-event__dot"
                  :class="`tool-event__dot--${toolAt(block.toolIndex)!.status}`"
                />
                <span>
                  {{
                    toolLabel(
                      toolAt(block.toolIndex)!.name,
                      toolAt(block.toolIndex)!.displayName,
                      toolAt(block.toolIndex)!.serverName,
                    )
                  }}
                </span>
                <span
                  v-if="approvalLabel(toolAt(block.toolIndex)!.approval)"
                  class="thought-chain__approval"
                >
                  {{ approvalLabel(toolAt(block.toolIndex)!.approval) }}
                </span>
                <span v-if="toolAt(block.toolIndex)!.summary" class="tool-event__summary">
                  {{ toolAt(block.toolIndex)!.summary }}
                </span>
              </div>
              <div
                v-else-if="block.kind === 'approval' && approvalById(block.approvalId)"
                class="approval-stack"
              >
                <ToolApprovalCard
                  :approval="approvalById(block.approvalId)!"
                  :busy="resolvingApprovalId === block.approvalId"
                  @decide="(id, ok) => emit('resolve-approval', id, ok)"
                />
              </div>
            </template>
          </div>
          <p v-if="thinking || !streamText" class="chat-message__placeholder stream-blocks__status">
            {{
              approvals?.some((item) => item.status === 'pending')
                ? '等待人工审批…'
                : thinking
                  ? `模型思考中… ${formatElapsedSeconds(elapsed)}`
                  : toolEvents.some((item) => item.status === 'running')
                    ? '正在调用工具…'
                    : '正在生成…'
            }}
          </p>
        </template>
        <template v-else>
          <details v-if="toolEvents.length || thinking" class="work-log" open>
            <summary class="work-log__summary">
              工作详情
              <span class="work-log__thinking">
                {{ thinking ? '模型思考中…' : '生成中…' }} {{ formatElapsedSeconds(elapsed) }}
              </span>
            </summary>
            <ul v-if="toolEvents.length" class="tool-events">
              <li v-for="(event, index) in toolEvents" :key="index" class="tool-event">
                <span class="tool-event__dot" :class="`tool-event__dot--${event.status}`" />
                <span>{{ toolLabel(event.name, event.displayName, event.serverName) }}</span>
                <span v-if="approvalLabel(event.approval)" class="thought-chain__approval">
                  {{ approvalLabel(event.approval) }}
                </span>
                <span v-if="event.summary" class="tool-event__summary">{{ event.summary }}</span>
              </li>
            </ul>
          </details>
          <div v-if="approvals?.length" class="approval-stack">
            <ToolApprovalCard
              v-for="item in approvals"
              :key="item.approval_id"
              :approval="item"
              :busy="resolvingApprovalId === item.approval_id"
              @decide="(id, ok) => emit('resolve-approval', id, ok)"
            />
          </div>
          <div class="chat-message__body">
            <MarkdownText v-if="streamText" :text="streamText" />
            <p v-else class="chat-message__placeholder">
              {{
                approvals?.some((item) => item.status === 'pending')
                  ? '等待人工审批…'
                  : toolEvents.length
                    ? '正在调用工具…'
                    : '正在生成…'
              }}
            </p>
          </div>
        </template>
      </article>
    </div>
  </div>
</template>

<style scoped>
/* Precision Reading Register: calm, centered editorial thread, zero visual noise */

.chat-thread {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 8px 4px 16px;
}

.chat-messages {
  display: flex;
  flex-direction: column;
  gap: 18px;
  max-width: 780px;
  margin: 0 auto;
  padding: 4px 0 8px;
}

.chat-message {
  position: relative;
  padding: 16px 20px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-lg);
  background: var(--bg-paper);
  box-shadow: var(--shadow-xs);
}

.chat-message--user {
  max-width: 82%;
  margin-left: auto;
  border-color: var(--accent-border);
  background: var(--accent-soft);
  box-shadow: none;
}

.chat-message--assistant {
  max-width: 100%;
}

.chat-message--highlight {
  animation: highlight-pulse 1.8s var(--ease-soft);
}

@keyframes highlight-pulse {
  0%,
  100% {
    box-shadow: var(--shadow-xs);
  }
  30% {
    box-shadow:
      0 0 0 2px var(--accent),
      0 10px 28px -8px rgba(var(--accent-rgb), 0.35);
  }
}

.chat-message__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 8px;
}

.chat-message__head-right {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  margin-left: auto;
}

.chat-message__role {
  font-family: var(--font-mono);
  font-size: 11.5px;
  font-weight: 600;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: var(--text-muted);
}

.chat-message--user .chat-message__role {
  color: var(--accent);
}

.chat-message__copy {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 2px 7px;
  border: 1px solid transparent;
  border-radius: var(--radius-xs);
  background: transparent;
  color: var(--text-muted);
  font-size: 11.5px;
  opacity: 0;
  cursor: pointer;
  transition:
    opacity var(--dur-1) var(--ease-soft),
    background-color var(--dur-1) var(--ease-soft),
    border-color var(--dur-1) var(--ease-soft),
    color var(--dur-1) var(--ease-soft);
}

.chat-message:hover .chat-message__copy,
.chat-message__copy:focus-visible,
.chat-message__copy--copied {
  opacity: 1;
}

.chat-message__copy:hover {
  border-color: var(--rule);
  background: var(--bg-subtle);
  color: var(--text);
}

.chat-message__copy--copied {
  border-color: var(--success-border);
  background: var(--success-soft);
  color: var(--success);
}

.chat-message__usage {
  font-family: var(--font-mono);
  font-size: 11.5px;
  color: var(--text-faint);
}

.chat-message__body {
  font-size: 14.5px;
  line-height: 1.78;
  color: var(--text-secondary);
  overflow-wrap: anywhere;
}

.chat-message--user .chat-message__body {
  color: var(--text);
}

.chat-message__text {
  margin: 0;
  white-space: pre-wrap;
}

.chat-message__placeholder {
  margin: 0;
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.chat-message__placeholder::after {
  content: '';
  display: inline-block;
  width: 7px;
  height: 13px;
  margin-left: 6px;
  vertical-align: -2px;
  border-radius: 2px;
  background: var(--accent);
  animation: caret 0.9s steps(2) infinite;
}

@keyframes caret {
  50% {
    opacity: 0;
  }
}

.message-attachments {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 10px;
}

.chip--file,
.chip--skill {
  max-width: 100%;
  color: var(--text-secondary);
}

.chip--skill {
  border-color: var(--tone-violet-border);
  background: var(--tone-violet-soft);
  color: var(--tone-violet);
}

.chip__hint {
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--text-muted);
}

.message-citations {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  margin-top: 14px;
  padding-top: 12px;
  border-top: 1px dashed var(--rule-strong);
}

.message-citations__label {
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--text-muted);
}

.chip--citation {
  border-color: var(--accent-border);
  background: var(--accent-soft);
  color: var(--accent);
  font-family: var(--font-mono);
  font-size: 11.5px;
  cursor: pointer;
}

.chip--citation:hover {
  border-color: var(--accent);
  background: var(--accent-soft-strong);
}

.message-citation-warning {
  display: flex;
  align-items: flex-start;
  gap: 7px;
  margin-top: 10px;
  padding: 8px 12px;
  border: 1px solid var(--warning-border);
  border-radius: var(--radius-sm);
  background: var(--warning-soft);
  font-size: var(--text-xs);
  line-height: 1.55;
  color: var(--text-secondary);
}

.message-citation-warning svg {
  color: var(--warning);
  flex-shrink: 0;
  margin-top: 2px;
}

.thought-chain {
  margin: 0 0 12px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--bg-subtle);
}

.thought-chain__summary {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 7px 11px;
  font-size: var(--text-xs);
  font-weight: 500;
  color: var(--text-muted);
  cursor: pointer;
  list-style: none;
}

.thought-chain__summary::-webkit-details-marker {
  display: none;
}

.thought-chain__summary:hover {
  color: var(--text);
}

.thought-chain__list {
  list-style: none;
  margin: 0;
  padding: 2px 11px 10px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.thought-chain__item {
  display: flex;
  align-items: baseline;
  gap: 8px;
  font-size: var(--text-xs);
  color: var(--text-secondary);
}

.thought-chain__dot {
  width: 6px;
  height: 6px;
  flex-shrink: 0;
  border-radius: 50%;
  background: var(--text-faint);
}

.thought-chain__dot--ok {
  background: var(--success);
}

.thought-chain__dot--fail {
  background: var(--danger);
}

.thought-chain__detail {
  color: var(--text-muted);
  font-family: var(--font-mono);
  font-size: 11.5px;
}

.thought-chain__direct {
  margin: 0;
  padding: 0 11px 10px;
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.work-log {
  margin: 0 0 12px;
  border: 1px solid var(--accent-border);
  border-radius: var(--radius-sm);
  background: var(--accent-soft);
}

.work-log__summary {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--accent);
  cursor: pointer;
  list-style: none;
}

.work-log__summary::-webkit-details-marker {
  display: none;
}

.work-log__thinking {
  margin-left: auto;
  font-family: var(--font-mono);
  font-weight: 500;
}

.tool-events {
  list-style: none;
  margin: 0;
  padding: 2px 12px 10px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.tool-event {
  display: flex;
  align-items: baseline;
  gap: 8px;
  font-size: var(--text-xs);
  color: var(--text-secondary);
}

.tool-event__dot {
  width: 6px;
  height: 6px;
  flex-shrink: 0;
  border-radius: 50%;
  background: var(--text-faint);
}

.tool-event__dot--running,
.tool-event__dot--pending {
  background: var(--warning);
  animation: pulse-soft 1.2s ease-in-out infinite;
}

.tool-event__dot--ok,
.tool-event__dot--completed {
  background: var(--success);
}

.tool-event__dot--fail,
.tool-event__dot--failed,
.tool-event__dot--error {
  background: var(--danger);
}

.tool-event__summary {
  color: var(--text-muted);
  font-family: var(--font-mono);
  font-size: 11.5px;
}

.chat-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 10px;
  height: 100%;
  min-height: 280px;
  padding: 36px 20px;
  text-align: center;
  color: var(--accent);
}

.chat-empty__title {
  margin: 4px 0 0;
  font-family: var(--font-display);
  font-size: 28px;
  font-weight: 400;
  color: var(--text);
}

.chat-empty__desc {
  margin: 0;
  max-width: 420px;
  font-size: var(--text-sm);
  line-height: 1.65;
  color: var(--text-muted);
}

.chat-context-divider {
  display: flex;
  align-items: center;
  gap: 14px;
  margin: 6px 0;
  font-size: var(--text-xs);
  color: var(--warning);
  text-align: center;
}

.chat-context-divider::before,
.chat-context-divider::after {
  content: '';
  flex: 1;
  height: 1px;
  background: linear-gradient(90deg, transparent, var(--warning-border), transparent);
}

.thought-chain__approval {
  padding: 1px 6px;
  border-radius: var(--radius-pill);
  background: var(--bg-subtle);
  border: 1px solid var(--rule);
  font-size: 11px;
  color: var(--text-muted);
}

.approval-stack {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.stream-blocks {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.stream-tool-row {
  display: flex;
  align-items: baseline;
  gap: 8px;
  padding: 7px 12px;
  border: 1px solid var(--accent-border);
  border-radius: var(--radius-sm);
  background: var(--accent-soft);
  font-size: var(--text-xs);
  color: var(--text-secondary);
}

.stream-blocks__status {
  margin-top: 8px;
}
</style>
