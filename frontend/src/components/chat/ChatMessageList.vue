<script setup lang="ts">
import { nextTick, ref } from 'vue'

import AppIcon from '@/components/AppIcon.vue'
import LoadingState from '@/components/LoadingState.vue'
import MarkdownText from '@/components/MarkdownText.vue'
import type { ChatToolEvent } from '@/composables/useChatStream'
import type { ChatMessage } from '@/api/types'
import {
  chainDuration,
  fileSourceLabel,
  fileStatusHint,
  formatElapsedSeconds,
  messageFiles,
  messageTools,
  toolLabel,
  usageLabel,
} from '@/utils/chat'

defineProps<{
  messages: ChatMessage[]
  loading: boolean
  loadError: string | null
  sending: boolean
  elapsed: number
  thinking: boolean
  streamText: string
  toolEvents: ChatToolEvent[]
  contextDividerIndex: number
}>()

const emit = defineEmits<{
  retry: []
  'open-citation': [fileId: string, page: number]
  'notify-info': [message: string]
}>()

const listRef = ref<HTMLElement | null>(null)
const highlightedMessageId = ref<string | null>(null)

async function scrollToBottom(): Promise<void> {
  await nextTick()
  const el = listRef.value
  if (!el) return
  const pin = () => {
    if (listRef.value === el) el.scrollTop = el.scrollHeight
  }
  pin()
  requestAnimationFrame(pin)
  // Layout can settle late (fonts, async panels above the thread, dev-mode CSS
  // injection); a few delayed passes keep the newest message in view.
  for (const delay of [80, 240, 600]) window.setTimeout(pin, delay)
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
  window.setTimeout(() => {
    if (highlightedMessageId.value === messageId) highlightedMessageId.value = null
  }, 2600)
}

defineExpose({
  scrollToBottom,
  scrollToMessage,
})
</script>

<template>
  <div ref="listRef" class="chat-thread">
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
        直接提问，或让 AI 读取 Task 文件、生成成果、启动正式执行。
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
                <span>{{ toolLabel(tool.name) }}</span>
                <span v-if="tool.summary" class="thought-chain__detail">{{ tool.summary }}</span>
              </li>
            </ol>
            <p v-else class="thought-chain__direct">直接回答，未调用工具。</p>
          </details>

          <header class="chat-message__head">
            <span class="chat-message__role">{{ message.role === 'user' ? 'You' : 'Assistant' }}</span>
            <span v-if="usageLabel(message.usage)" class="chat-message__usage">
              {{ usageLabel(message.usage) }}
            </span>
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
            <MarkdownText v-if="message.role === 'assistant'" :text="message.content" />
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
              :title="`打开 ${citation.filename} 第 ${citation.page_no} 页`"
              @click="emit('open-citation', citation.file_id, citation.page_no)"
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
              <span>{{ toolLabel(event.name) }}</span>
              <span v-if="event.summary" class="tool-event__summary">{{ event.summary }}</span>
            </li>
          </ul>
        </details>
        <div class="chat-message__body">
          <MarkdownText v-if="streamText" :text="streamText" />
          <p v-else class="chat-message__placeholder">
            {{ toolEvents.length ? '正在调用工具…' : '正在生成…' }}
          </p>
        </div>
      </article>
    </div>
  </div>
</template>

<style scoped>
.chat-thread {
  flex: 1;
  min-height: 0;
  max-height: none;
  overflow-y: auto;
  padding: 6px 6px 6px 2px;
}

.chat-messages {
  display: flex;
  flex-direction: column;
  gap: 14px;
  padding: 2px 0 4px;
}

.chat-message {
  position: relative;
  padding: 13px 16px 14px;
  border: 1px solid rgba(255, 255, 255, 0.07);
  border-radius: 14px;
  background: linear-gradient(
    160deg,
    rgba(255, 255, 255, 0.045) 0%,
    rgba(255, 255, 255, 0.012) 100%
  );
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.05);
  animation: bubble-in 320ms var(--ease-out) both;
}

@keyframes bubble-in {
  from {
    opacity: 0;
    transform: translateY(8px);
  }
}

.chat-message--user {
  max-width: 84%;
  margin-left: auto;
  border-color: rgba(217, 164, 65, 0.26);
  background: linear-gradient(
    135deg,
    rgba(217, 164, 65, 0.2) 0%,
    rgba(217, 164, 65, 0.07) 100%
  );
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.08),
    0 10px 30px -22px rgba(217, 164, 65, 0.9);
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
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.05);
  }
  30% {
    box-shadow:
      0 0 0 1px rgba(230, 182, 89, 0.6),
      0 0 28px -4px rgba(217, 164, 65, 0.55);
  }
}

.chat-message__head {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 8px;
}

.chat-message__role {
  font-family: var(--font-mono);
  font-size: 10.5px;
  letter-spacing: 0.16em;
  color: var(--text-faint);
}

.chat-message--user .chat-message__role {
  color: #b9cdff;
}

.chat-message__usage {
  margin-left: auto;
  font-family: var(--font-mono);
  font-size: 10.5px;
  letter-spacing: 0.06em;
  color: var(--text-faint);
}

.chat-message__body {
  font-size: 13.5px;
  line-height: 1.75;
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
  font-size: 12px;
  color: var(--text-faint);
}

.chat-message__placeholder::after {
  content: '';
  display: inline-block;
  width: 7px;
  height: 13px;
  margin-left: 5px;
  vertical-align: -2px;
  background: var(--aqua);
  box-shadow: 0 0 10px rgba(217, 164, 65, 0.8);
  animation: caret 1s steps(2) infinite;
}

@keyframes caret {
  50% {
    opacity: 0;
  }
}

.message-attachments {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  margin-bottom: 9px;
}

.chip--file,
.chip--skill {
  max-width: 100%;
  color: var(--text-secondary);
}

.chip--skill {
  border-color: rgba(196, 168, 255, 0.34);
  background: rgba(196, 168, 255, 0.1);
  color: #d8c8ff;
}

.chip__hint {
  font-family: var(--font-mono);
  font-size: 8.5px;
  letter-spacing: 0.04em;
  color: var(--text-faint);
}

.message-citations {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  margin-top: 11px;
  padding-top: 10px;
  border-top: 1px dashed rgba(255, 255, 255, 0.07);
}

.message-citations__label {
  font-family: var(--font-mono);
  font-size: 10.5px;
  letter-spacing: 0.14em;
  color: var(--text-faint);
}

.chip--citation {
  border-color: rgba(230, 182, 89, 0.3);
  background: rgba(217, 164, 65, 0.08);
  color: #b9edff;
  cursor: pointer;
  transition:
    border-color var(--dur-1) var(--ease-soft),
    box-shadow var(--dur-2) var(--ease-soft),
    transform var(--dur-1) var(--ease-soft);
}

.chip--citation:hover {
  border-color: rgba(230, 182, 89, 0.6);
  box-shadow: 0 0 18px -4px rgba(217, 164, 65, 0.7);
  transform: translateY(-1px);
}

.message-citation-warning {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  margin-top: 9px;
  padding: 7px 10px;
  border: 1px solid rgba(251, 191, 36, 0.28);
  border-radius: 8px;
  background: rgba(251, 191, 36, 0.07);
  font-size: 12px;
  line-height: 1.5;
  color: #f0d9a4;
}

.thought-chain {
  margin: 0 0 10px;
  border: 1px solid rgba(255, 255, 255, 0.06);
  border-radius: 10px;
  background: rgba(0, 0, 0, 0.22);
}

.thought-chain__summary {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px 10px;
  font-family: var(--font-mono);
  font-size: 10.5px;
  letter-spacing: 0.08em;
  color: var(--text-faint);
  cursor: pointer;
  list-style: none;
}

.thought-chain__summary::-webkit-details-marker {
  display: none;
}

.thought-chain__summary:hover {
  color: var(--text-muted);
}

.thought-chain__list {
  list-style: none;
  margin: 0;
  padding: 2px 10px 8px;
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.thought-chain__item {
  display: flex;
  align-items: baseline;
  gap: 7px;
  font-size: 12px;
  color: var(--text-muted);
}

.thought-chain__dot {
  width: 5px;
  height: 5px;
  flex-shrink: 0;
  border-radius: 50%;
  background: var(--text-faint);
}

.thought-chain__dot--ok {
  background: var(--success);
  box-shadow: 0 0 8px 1px rgba(74, 222, 128, 0.55);
}

.thought-chain__dot--fail {
  background: var(--danger);
  box-shadow: 0 0 8px 1px rgba(251, 113, 133, 0.55);
}

.thought-chain__detail {
  color: var(--text-faint);
  font-family: var(--font-mono);
  font-size: 10.5px;
}

.thought-chain__direct {
  margin: 0;
  padding: 0 10px 8px;
  font-size: 12px;
  color: var(--text-faint);
}

.work-log {
  margin: 0 0 10px;
  border: 1px solid rgba(217, 164, 65, 0.2);
  border-radius: 10px;
  background: rgba(217, 164, 65, 0.06);
}

.work-log__summary {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 7px 10px;
  font-family: var(--font-mono);
  font-size: 10.5px;
  letter-spacing: 0.1em;
  color: #b9cdff;
  cursor: pointer;
  list-style: none;
}

.work-log__summary::-webkit-details-marker {
  display: none;
}

.work-log__thinking {
  margin-left: auto;
  color: var(--aqua);
  text-transform: none;
  letter-spacing: 0.02em;
}

.tool-events {
  list-style: none;
  margin: 0;
  padding: 2px 10px 9px;
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.tool-event {
  display: flex;
  align-items: baseline;
  gap: 7px;
  font-size: 12px;
  color: var(--text-muted);
}

.tool-event__dot {
  width: 5px;
  height: 5px;
  flex-shrink: 0;
  border-radius: 50%;
  background: var(--text-faint);
}

.tool-event__dot--running,
.tool-event__dot--pending {
  background: var(--warning);
  box-shadow: 0 0 8px 1px rgba(251, 191, 36, 0.6);
}

.tool-event__dot--ok,
.tool-event__dot--completed {
  background: var(--success);
  box-shadow: 0 0 8px 1px rgba(74, 222, 128, 0.6);
}

.tool-event__dot--fail,
.tool-event__dot--failed,
.tool-event__dot--error {
  background: var(--danger);
  box-shadow: 0 0 8px 1px rgba(251, 113, 133, 0.6);
}

.tool-event__summary {
  color: var(--text-faint);
  font-family: var(--font-mono);
  font-size: 10.5px;
}

.chat-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
  height: 100%;
  min-height: 220px;
  padding: 32px 20px;
  text-align: center;
  color: var(--accent);
}

.chat-empty svg {
  filter: drop-shadow(0 0 16px rgba(230, 182, 89, 0.6));
}

.chat-empty__title {
  margin: 4px 0 0;
  font-size: 16px;
  font-weight: 600;
  letter-spacing: -0.02em;
  color: var(--text);
}

.chat-empty__desc {
  margin: 0;
  max-width: 420px;
  font-size: 12px;
  line-height: 1.65;
  color: var(--text-faint);
}

.chat-context-divider {
  display: flex;
  align-items: center;
  gap: 12px;
  margin: 4px 0;
  font-family: var(--font-mono);
  font-size: 10.5px;
  letter-spacing: 0.1em;
  color: var(--text-faint);
  text-align: center;
}

.chat-context-divider::before,
.chat-context-divider::after {
  content: '';
  flex: 1;
  height: 1px;
  background: linear-gradient(
    90deg,
    transparent,
    rgba(251, 191, 36, 0.35),
    transparent
  );
}
</style>
