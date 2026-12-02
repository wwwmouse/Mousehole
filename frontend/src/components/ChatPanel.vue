<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import AppIcon from '@/components/AppIcon.vue'
import LoadingState from '@/components/LoadingState.vue'
import MarkdownText from '@/components/MarkdownText.vue'
import ModelControls from '@/components/ModelControls.vue'
import RunProgress from '@/components/RunProgress.vue'
import { useChatStream } from '@/composables/useChatStream'
import type { ChatStreamDone } from '@/api/chat'
import {
  getArtifact,
  listSkills,
  listTaskMessages,
  removeTaskFileOverride,
  setConversationContext,
  uploadTaskTemporaryFile,
} from '@/api/endpoints'
import type {
  Artifact,
  ChatMessage,
  ModelInfo,
  Skill,
  Task,
  TaskAvailableFile,
  TaskUsage,
} from '@/api/types'
import { useAppStore } from '@/stores/app'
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
import { SUPPORTED_FILE_ACCEPT } from '@/utils/fileTypes'
import { errorMessage } from '@/utils/errors'

const props = defineProps<{
  taskId: string
  hasModel: boolean
  task: Task
  models: ModelInfo[]
  highlightMessageId?: string | null
}>()
const emit = defineEmits<{
  'usage-updated': [usage: TaskUsage | null]
  'task-updated': [task: Task]
  'open-artifacts': []
  'open-citation': [fileId: string, page: number]
}>()

const app = useAppStore()
const router = useRouter()

const messages = ref<ChatMessage[]>([])
const taskUsage = ref<TaskUsage | null>(null)
const contextCleared = ref(false)
const contextStartSequence = ref<number | null>(null)
const clearingContext = ref(false)
const loading = ref(true)
const loadError = ref<string | null>(null)
const input = ref('')
// Phase 5 H4: per-turn tool switch. Memory-only (no persistence) so it always
// starts enabled after a refresh.
const mode = ref<'chat' | 'work'>('work')
const listRef = ref<HTMLElement | null>(null)
const inputRef = ref<HTMLTextAreaElement | null>(null)
const highlightedMessageId = ref<string | null>(null)

const menuOpen = ref(false)
const fileInput = ref<HTMLInputElement | null>(null)
const uploading = ref(false)
const extraFiles = ref<TaskAvailableFile[]>([])
const librarySkills = ref<Skill[]>([])
const skillPickerOpen = ref(false)
const selectedSkill = ref<Skill | null>(null)
const selectedSkillId = computed(() => selectedSkill.value?.id ?? '')
const runRefreshKey = ref(0)
const turnArtifacts = ref<Artifact[]>([])

const {
  sending,
  elapsed,
  thinking,
  streamText,
  toolEvents,
  error: streamError,
  begin: beginStream,
  setError: setStreamError,
  run: runStream,
  stop: stopStream,
  dispose: disposeStream,
} = useChatStream({ onDone: handleStreamDone })

const selectedSkillLabel = computed(() => selectedSkill.value?.name ?? '')

// 分隔线插在第一条「模型仍能读取」的消息之前；如果没有这样的消息，
// 就放在最后一条历史消息之后。
const contextDividerIndex = computed(() => {
  if (contextStartSequence.value == null) return -1
  const boundary = contextStartSequence.value
  const index = messages.value.findIndex((item) => item.sequence >= boundary)
  return index === -1 ? messages.value.length : index
})

function handleStreamDone(data: ChatStreamDone): void {
  taskUsage.value = data.task_usage as TaskUsage | null
  if (data.executions.length) {
    runRefreshKey.value += 1
    app.notify('info', '已启动执行')
  }
  if (data.artifacts.length) {
    void loadTurnArtifacts(data.artifacts)
  }
}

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

// Keep the in-flight assistant bubble pinned to the bottom while the stream
// updates text / thinking state / tool events.
watch([streamText, thinking, toolEvents], () => {
  if (sending.value) void scrollToBottom()
})

async function scrollToMessage(messageId: string): Promise<void> {
  await nextTick()
  const el = listRef.value?.querySelector<HTMLElement>(
    '[data-message-id="' + messageId + '"]',
  )
  if (!el) {
    app.notify('info', '原消息不在当前对话窗口中')
    return
  }
  el.scrollIntoView({ block: 'center', behavior: 'smooth' })
  highlightedMessageId.value = messageId
  window.setTimeout(() => {
    if (highlightedMessageId.value === messageId) highlightedMessageId.value = null
  }, 2600)
}

watch(
  () => props.highlightMessageId,
  (id) => {
    if (id) void scrollToMessage(id)
  },
)

async function load(): Promise<void> {
  loading.value = true
  loadError.value = null
  try {
    const data = await listTaskMessages(props.taskId)
    messages.value = data.messages
    taskUsage.value = data.task_usage
    contextCleared.value = Boolean(data.context_cleared)
    contextStartSequence.value = data.context_start_sequence ?? null
    if (props.highlightMessageId) void scrollToMessage(props.highlightMessageId)
    emit('usage-updated', data.task_usage)
    await scrollToBottom()
  } catch (error) {
    loadError.value = errorMessage(error)
  } finally {
    // Flip loading before scrolling: the thread only grows to full height once
    // the messages render, so an earlier scroll would land on the spinner.
    loading.value = false
    await nextTick()
    void scrollToBottom()
  }
}

async function toggleContext(): Promise<void> {  if (clearingContext.value) return
  clearingContext.value = true
  try {
    const next = !contextCleared.value
    const data = await setConversationContext(props.taskId, next)
    contextCleared.value = data.context_cleared
    contextStartSequence.value = data.context_start_sequence ?? null
    app.notify(
      'success',
      data.context_cleared
        ? '已清空上下文：后续请求不会携带此前消息（历史仍保留）'
        : '已恢复完整上下文',
    )
  } catch (error) {
    app.notifyError(error)
  } finally {
    clearingContext.value = false
  }
}

function resizeInput(): void {
  const el = inputRef.value
  if (!el) return
  el.style.height = 'auto'
  el.style.height = `${Math.min(el.scrollHeight, 160)}px`
}

function toggleMenu(): void {
  menuOpen.value = !menuOpen.value
}

function pickFile(): void {
  fileInput.value?.click()
}

async function onFileSelected(event: Event): Promise<void> {
  const inputEl = event.target as HTMLInputElement
  const file = inputEl.files?.[0]
  inputEl.value = ''
  if (!file) return
  uploading.value = true
  try {
    const uploaded = await uploadTaskTemporaryFile(props.taskId, file)
    extraFiles.value = [
      ...extraFiles.value,
      { file: uploaded, source: 'temporary' },
    ]
    app.notify('success', `已附加「${uploaded.filename}」（仅本轮）`)
  } catch (error) {
    app.notifyError(error)
  } finally {
    uploading.value = false
  }
}

async function removeExtra(item: TaskAvailableFile): Promise<void> {
  try {
    await removeTaskFileOverride(props.taskId, item.file.id)
    extraFiles.value = extraFiles.value.filter(
      (entry) => entry.file.id !== item.file.id,
    )
  } catch (error) {
    app.notifyError(error)
  }
}

async function openSkillPicker(): Promise<void> {
  try {
    librarySkills.value = await listSkills()
    skillPickerOpen.value = true
  } catch (error) {
    app.notifyError(error)
  }
}

function chooseSkill(skill: Skill): void {
  selectedSkill.value = skill
  skillPickerOpen.value = false
  menuOpen.value = false
}

function clearSelectedSkill(): void {
  selectedSkill.value = null
}

function goSkillLibrary(): void {
  menuOpen.value = false
  void router.push('/skills')
}

async function loadTurnArtifacts(ids: string[]): Promise<void> {
  try {
    const items = await Promise.all(ids.map((id) => getArtifact(id)))
    turnArtifacts.value = items
    app.notify('success', '本轮生成了 ' + items.length + ' 个成果')
  } catch {
    turnArtifacts.value = []
  }
}

function openArtifacts(): void {
  emit('open-artifacts')
}

async function send(): Promise<void> {
  const content = input.value.trim()
  if (!content || sending.value) return
  if (!props.hasModel) {
    setStreamError(
      '尚未配置可用模型：请先在 Settings 配置 DeepSeek API Key 或启用 Ollama。',
    )
    return
  }

  input.value = ''
  resizeInput()
  turnArtifacts.value = []
  menuOpen.value = false
  beginStream()

  const attachmentIds = extraFiles.value.map((item) => item.file.id)
  const skillId = selectedSkillId.value || undefined
  const pendingMetadata = {
    skill: selectedSkill.value
      ? { id: selectedSkill.value.id, name: selectedSkill.value.name }
      : null,
    files: extraFiles.value.map((item) => ({
      filename: item.file.filename,
      source: 'temporary',
      status: 'included' as const,
    })),
  }
  extraFiles.value = []
  // 发送后清空输入栏的 Skill 选择（Task 引用仍保留，可在「+」中重新选择）
  selectedSkill.value = null
  messages.value = [
    ...messages.value,
    {
      id: `pending-${Date.now()}`,
      conversation_id: '',
      role: 'user',
      content,
      sequence: 0,
      usage: null,
      metadata: pendingMetadata,
      created_at: new Date().toISOString(),
    },
  ]
  await scrollToBottom()

  const outcome = await runStream(props.taskId, {
    content,
    skill_id: skillId,
    file_ids: attachmentIds.length ? attachmentIds : undefined,
    mode: mode.value,
  })
  if (outcome === 'aborted') app.notify('info', '已停止生成')
  await load()
  // 临时文件仅用于刚发送的这一轮，不再写入 Task 可用上下文。
  extraFiles.value = []
  if (outcome === 'error') app.notify('error', '对话未完成，请查看错误信息')
}

function stop(): void {
  stopStream()
}

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault()
    void send()
  }
}

function onClickOutside(event: MouseEvent): void {
  const target = event.target as HTMLElement | null
  if (target?.closest('.composer')) return
  menuOpen.value = false
  skillPickerOpen.value = false
}

onMounted(() => {
  void load()
  document.addEventListener('click', onClickOutside)
})

onBeforeUnmount(() => {
  document.removeEventListener('click', onClickOutside)
  disposeStream()
})
</script>

<template>
  <section class="chat-panel">
    <div v-if="taskUsage && taskUsage.total_tokens" class="chat-usage">
      <span class="chat-usage__total">
        本任务累计 <strong>{{ taskUsage.total_tokens }}</strong> tokens
      </span>
      <span class="chat-usage__detail">
        prompt {{ taskUsage.prompt_tokens ?? 0 }} · completion {{ taskUsage.completion_tokens ?? 0 }}
      </span>
    </div>

    <RunProgress :task-id="taskId" :refresh-key="runRefreshKey" />

    <div
      v-if="messages.length"
      class="chat-context"
      :class="{ 'chat-context--cleared': contextCleared }"
    >
      <span class="chat-context__text">
        {{
          contextCleared
            ? '已清空上下文：模型不会读取此前的消息，历史仍可查看。'
            : '模型会读取本任务的最近对话；消息较多时可清空上下文以减轻 token 压力。'
        }}
      </span>
      <button
        type="button"
        class="btn btn--ghost btn--sm"
        :disabled="clearingContext"
        @click="toggleContext"
      >
        {{ contextCleared ? '恢复完整上下文' : '清空上下文' }}
      </button>
    </div>

    <div v-if="!hasModel" class="notice notice--warning">
      <AppIcon name="alert" :size="15" />
      <span>尚未配置可用模型：请先在 Settings 中配置 DeepSeek API Key 或启用 Ollama。</span>
    </div>

    <div ref="listRef" class="chat-thread">
      <LoadingState v-if="loading" compact label="正在加载对话…" />

      <div v-else-if="loadError" class="panel panel--error">
        <AppIcon name="alert" :size="16" />
        <div>
          <p class="panel--error__title">对话加载失败</p>
          <p class="panel--error__desc">{{ loadError }}</p>
        </div>
        <button type="button" class="btn btn--ghost btn--sm" @click="load">重试</button>
      </div>

      <div v-else-if="messages.length === 0 && !sending" class="chat-empty">
        <AppIcon name="sparkles" :size="22" />
        <p class="chat-empty__title">开始对话</p>
        <p class="chat-empty__desc">
          直接提问，或让 AI 读取 Task 文件、生成成果、启动正式执行。上传文件与引用 Skill
          在输入框左下角的「+」里。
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
                v-for="(tool, index) in messageTools(message)"
                :key="index"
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
              v-for="(citation, index) in message.metadata.citations"
              :key="`${citation.file_id}-${citation.page_no}-${index}`"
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

    <div v-if="turnArtifacts.length" class="artifact-receipt" role="status">
      <span class="artifact-receipt__icon"><AppIcon name="file" :size="18" /></span>
      <div class="artifact-receipt__body">
        <p class="artifact-receipt__title">本轮生成了 {{ turnArtifacts.length }} 个成果</p>
        <p class="artifact-receipt__meta">
          {{ turnArtifacts.map((item) => item.title).join(' · ') }}
        </p>
      </div>
      <button type="button" class="btn btn--primary btn--sm" @click="openArtifacts">
        查看成果
      </button>
    </div>

    <div v-if="streamError" class="panel panel--error chat-error">
      <AppIcon name="alert" :size="16" />
      <div>
        <p class="panel--error__title">本次对话失败</p>
        <p class="panel--error__desc">{{ streamError }}</p>
      </div>
    </div>

    <div class="composer">
      <div v-if="extraFiles.length || selectedSkill" class="composer__chips">
        <span v-for="item in extraFiles" :key="item.file.id" class="chip chip--file">
          <AppIcon name="file" :size="11" />
          {{ item.file.filename }}
          <button
            type="button"
            class="chip__close"
            title="移除临时引用"
            @click="removeExtra(item)"
          >
            <AppIcon name="close" :size="10" />
          </button>
        </span>
        <span v-if="selectedSkill" class="chip chip--skill">
          <AppIcon name="sparkles" :size="11" />
          {{ selectedSkillLabel }}
          <button
            type="button"
            class="chip__close"
            title="取消选择"
            @click="clearSelectedSkill()"
          >
            <AppIcon name="close" :size="10" />
          </button>
        </span>
      </div>

      <div class="composer__box">
        <textarea
          ref="inputRef"
          v-model="input"
          class="composer__input"
          rows="2"
          :placeholder="hasModel ? '输入消息…（Enter 发送，Shift+Enter 换行）' : '请先配置模型'"
          :disabled="sending"
          aria-label="对话输入框"
          @input="resizeInput"
          @keydown="onKeydown"
        />
        <div class="composer__bar">
          <div class="composer__left">
            <button
              type="button"
              class="composer__plus"
              title="添加文件 / 引用 Skill"
              :disabled="sending"
              @click.stop="toggleMenu"
            >
              <AppIcon name="plus" :size="15" />
            </button>
            <div v-if="menuOpen" class="composer__menu" @click.stop>
              <button type="button" class="composer__menu-item" @click="pickFile">
                <AppIcon name="upload" :size="14" />
                上传文件（临时引用）
              </button>
              <button type="button" class="composer__menu-item" @click="openSkillPicker">
                <AppIcon name="sparkles" :size="14" />
                引用 Skill
              </button>
              <button type="button" class="composer__menu-item" @click="goSkillLibrary">
                <AppIcon name="library" :size="14" />
                管理 Skill Library
              </button>
            </div>
            <input
              ref="fileInput"
              class="hidden-input"
              type="file"
              :accept="SUPPORTED_FILE_ACCEPT"
              @change="onFileSelected"
            />
            <span v-if="uploading" class="composer__hint">上传中…</span>
            <ModelControls
              :task="task"
              :models="models"
              @task-updated="emit('task-updated', $event)"
              @notify="app.notify('error', $event)"
            />
          </div>
          <div class="composer__right">
            <div class="composer__mode" role="group" aria-label="对话模式">
              <button
                type="button"
                class="composer__mode-btn"
                :class="{ 'composer__mode-btn--active': mode === 'chat' }"
                :aria-pressed="mode === 'chat'"
                :disabled="sending"
                title="对话模式：不调用工具，适合问答与讨论"
                @click="mode = 'chat'"
              >
                对话
              </button>
              <button
                type="button"
                class="composer__mode-btn"
                :class="{ 'composer__mode-btn--active': mode === 'work' }"
                :aria-pressed="mode === 'work'"
                :disabled="sending"
                title="工作模式：可调用工具（读取文件 / 保存成果 / 启动执行），由模型自行判断"
                @click="mode = 'work'"
              >
                工作
              </button>
            </div>
            <button v-if="sending" type="button" class="btn btn--ghost btn--sm" @click="stop">
              停止
            </button>
            <button
              v-else
              type="button"
              class="btn btn--primary btn--sm"
              :disabled="!input.trim() || !hasModel"
              @click="send"
            >
              <AppIcon name="send" :size="14" />
              发送
            </button>
          </div>
        </div>
      </div>

      <div v-if="skillPickerOpen" class="skill-picker" @click.stop>
        <header class="skill-picker__head">
          <span>引用 Skill</span>
          <button type="button" class="btn btn--ghost btn--sm" @click="skillPickerOpen = false">
            关闭
          </button>
        </header>
        <p class="skill-picker__label">从 Skill Library 选择（仅对下一条消息生效）</p>
        <ul class="skill-picker__list">
          <li v-for="skill in librarySkills" :key="skill.id" class="skill-picker__row">
            <button
              type="button"
              class="skill-picker__pick"
              :class="{ 'skill-picker__pick--active': selectedSkillId === skill.id }"
              @click="chooseSkill(skill)"
            >
              <span class="skill-picker__name">{{ skill.name }}</span>
              <span class="skill-picker__desc">{{ skill.description }}</span>
            </button>
            <span v-if="selectedSkillId === skill.id" class="chip chip--muted">已选</span>
          </li>
        </ul>
      </div>
    </div>
  </section>
</template>
<style scoped>
.chat-panel {
  display: flex;
  flex-direction: column;
  gap: 10px;
  height: 100%;
  min-height: 0;
  padding: 14px 16px 12px;
}

/* ------------------------------- usage bar -------------------------------- */

.chat-usage {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  padding: 0 4px 10px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.055);
  font-family: var(--font-mono);
}

.chat-usage__total {
  font-size: 10.5px;
  letter-spacing: 0.1em;
  text-transform: uppercase;
  color: var(--text-muted);
}

.chat-usage__total strong {
  color: var(--aqua);
  font-weight: 600;
}

.chat-usage__detail {
  font-size: 10.5px;
  letter-spacing: 0.06em;
  color: var(--text-faint);
}

/* ----------------------------- context banner ----------------------------- */

.chat-context {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 8px 10px 8px 12px;
  border: 1px solid var(--glass-border);
  border-left: 2px solid rgba(122, 162, 255, 0.55);
  border-radius: 8px;
  background: rgba(122, 162, 255, 0.06);
}

.chat-context__text {
  font-size: 12px;
  line-height: 1.5;
  color: var(--text-muted);
}

.chat-context--cleared {
  border-left-color: rgba(251, 191, 36, 0.6);
  background: rgba(251, 191, 36, 0.06);
}

.chat-context--cleared .chat-context__text {
  color: #e8cf9a;
}

/* -------------------------------- thread ---------------------------------- */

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
  border-color: rgba(122, 162, 255, 0.26);
  background: linear-gradient(
    135deg,
    rgba(79, 124, 255, 0.2) 0%,
    rgba(34, 211, 238, 0.07) 100%
  );
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.08),
    0 10px 30px -22px rgba(79, 124, 255, 0.9);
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
      0 0 0 1px rgba(110, 231, 255, 0.6),
      0 0 28px -4px rgba(34, 211, 238, 0.55);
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
  text-transform: uppercase;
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
  box-shadow: 0 0 10px rgba(34, 211, 238, 0.8);
  animation: caret 1s steps(2) infinite;
}

@keyframes caret {
  50% {
    opacity: 0;
  }
}

/* ---------------------------- attachments / cites -------------------------- */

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
  text-transform: uppercase;
}

.chip__close {
  display: grid;
  place-items: center;
  width: 15px;
  height: 15px;
  margin-right: -4px;
  padding: 0;
  border: 0;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.08);
  color: var(--text-muted);
  cursor: pointer;
}

.chip__close:hover {
  background: rgba(251, 113, 133, 0.24);
  color: #ffd9df;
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
  text-transform: uppercase;
  color: var(--text-faint);
}

.chip--citation {
  border-color: rgba(110, 231, 255, 0.3);
  background: rgba(34, 211, 238, 0.08);
  color: #b9edff;
  cursor: pointer;
  transition:
    border-color var(--dur-1) var(--ease-soft),
    box-shadow var(--dur-2) var(--ease-soft),
    transform var(--dur-1) var(--ease-soft);
}

.chip--citation:hover {
  border-color: rgba(110, 231, 255, 0.6);
  box-shadow: 0 0 18px -4px rgba(34, 211, 238, 0.7);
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

/* ------------------------------ thought chain ----------------------------- */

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
  text-transform: uppercase;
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

/* -------------------------------- work log -------------------------------- */

.work-log {
  margin: 0 0 10px;
  border: 1px solid rgba(122, 162, 255, 0.2);
  border-radius: 10px;
  background: rgba(79, 124, 255, 0.06);
}

.work-log__summary {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 7px 10px;
  font-family: var(--font-mono);
  font-size: 10.5px;
  letter-spacing: 0.1em;
  text-transform: uppercase;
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

/* -------------------------------- empty ----------------------------------- */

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
  filter: drop-shadow(0 0 16px rgba(110, 231, 255, 0.6));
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

/* ------------------------------ divider ----------------------------------- */

.chat-context-divider {
  display: flex;
  align-items: center;
  gap: 12px;
  margin: 4px 0;
  font-family: var(--font-mono);
  font-size: 10.5px;
  letter-spacing: 0.1em;
  text-transform: uppercase;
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

/* --------------------------- artifact receipt ------------------------------ */

.artifact-receipt {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-top: 2px;
  padding: 10px 12px;
  border: 1px solid rgba(110, 231, 255, 0.26);
  border-radius: 12px;
  background: linear-gradient(
    110deg,
    rgba(34, 211, 238, 0.12) 0%,
    rgba(79, 124, 255, 0.08) 100%
  );
  box-shadow: 0 0 32px -18px rgba(34, 211, 238, 0.9);
}

.artifact-receipt__icon {
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  flex-shrink: 0;
  border-radius: 9px;
  background: rgba(34, 211, 238, 0.14);
  color: var(--aqua);
  box-shadow: inset 0 0 0 1px rgba(110, 231, 255, 0.28);
}

.artifact-receipt__body {
  min-width: 0;
  flex: 1;
}

.artifact-receipt__title {
  margin: 0;
  font-size: 13px;
  font-weight: 600;
  color: var(--text);
}

.artifact-receipt__meta {
  margin: 2px 0 0;
  font-family: var(--font-mono);
  font-size: 10.5px;
  color: var(--text-muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.chat-error {
  margin-top: 2px;
}

/* -------------------------------- composer -------------------------------- */

.composer {
  position: relative;
  margin-top: 2px;
  padding-top: 4px;
}

.composer__chips {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  margin-bottom: 7px;
}

.composer__box {
  display: flex;
  flex-direction: column;
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 14px;
  background: rgba(6, 8, 14, 0.55);
  transition:
    border-color var(--dur-2) var(--ease-soft),
    box-shadow var(--dur-2) var(--ease-soft),
    background var(--dur-2) var(--ease-soft);
}

.composer__box:focus-within {
  border-color: rgba(122, 162, 255, 0.55);
  background: rgba(8, 11, 20, 0.72);
  box-shadow:
    0 0 0 3px rgba(79, 124, 255, 0.14),
    0 0 30px -8px rgba(34, 211, 238, 0.55);
}

.composer__input {
  width: 100%;
  min-height: 46px;
  max-height: 168px;
  padding: 12px 14px 4px;
  border: 0;
  background: transparent;
  color: var(--text);
  font-size: 13.5px;
  line-height: 1.6;
  resize: none;
  outline: none;
}

.composer__input::placeholder {
  color: var(--text-faint);
}

.composer__bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 6px 8px 8px 10px;
}

.composer__left,
.composer__right {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.composer__plus {
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  padding: 0;
  border: 1px solid var(--glass-border);
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.04);
  color: var(--text-muted);
  cursor: pointer;
  transition:
    background var(--dur-1) var(--ease-soft),
    color var(--dur-1) var(--ease-soft),
    border-color var(--dur-1) var(--ease-soft);
}

.composer__plus:hover {
  border-color: rgba(122, 162, 255, 0.4);
  background: rgba(122, 162, 255, 0.12);
  color: var(--text);
}

.composer__hint {
  font-family: var(--font-mono);
  font-size: 10.5px;
  letter-spacing: 0.06em;
  color: var(--warning);
}

.composer__menu {
  position: absolute;
  bottom: calc(100% + 8px);
  left: 0;
  z-index: var(--z-popover);
  min-width: 232px;
  padding: 5px;
  border: 1px solid var(--glass-border);
  border-radius: 12px;
  background: rgba(12, 15, 24, 0.97);
  box-shadow: var(--shadow-lg), 0 0 0 1px rgba(122, 162, 255, 0.08);
}

.composer__menu-item {
  display: flex;
  align-items: center;
  gap: 9px;
  width: 100%;
  padding: 8px 10px;
  border: 0;
  border-radius: 8px;
  background: transparent;
  color: var(--text-secondary);
  font-size: 13px;
  text-align: left;
  cursor: pointer;
}

.composer__menu-item:hover {
  background: rgba(122, 162, 255, 0.12);
  color: var(--text);
}

.composer__mode {
  display: inline-flex;
  gap: 2px;
  padding: 2px;
  border: 1px solid var(--glass-border);
  border-radius: 8px;
  background: rgba(0, 0, 0, 0.28);
}

.composer__mode-btn {
  padding: 4px 9px;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--text-faint);
  font-family: var(--font-mono);
  font-size: 10.5px;
  letter-spacing: 0.08em;
  cursor: pointer;
  transition:
    background var(--dur-1) var(--ease-soft),
    color var(--dur-1) var(--ease-soft);
}

.composer__mode-btn:hover {
  color: var(--text);
}

.composer__mode-btn--active {
  background: rgba(122, 162, 255, 0.18);
  color: #cfe0ff;
  box-shadow: inset 0 0 0 1px rgba(122, 162, 255, 0.3);
}

.hidden-input {
  display: none;
}

/* ------------------------------ skill picker ------------------------------- */

.skill-picker {
  position: absolute;
  right: 16px;
  bottom: 92px;
  z-index: var(--z-popover);
  width: 380px;
  max-height: 360px;
  overflow-y: auto;
  padding: 12px;
  border: 1px solid var(--glass-border);
  border-radius: 14px;
  background: rgba(12, 15, 24, 0.98);
  box-shadow: var(--shadow-lg);
}

.skill-picker__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 6px;
  font-size: 13px;
  font-weight: 600;
  color: var(--text);
}

.skill-picker__label {
  margin: 0 0 8px;
  font-family: var(--font-mono);
  font-size: 10.5px;
  letter-spacing: 0.06em;
  color: var(--text-faint);
}

.skill-picker__list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.skill-picker__row {
  display: flex;
  align-items: center;
  gap: 6px;
}

.skill-picker__pick {
  display: flex;
  flex-direction: column;
  gap: 2px;
  flex: 1;
  min-width: 0;
  padding: 8px 10px;
  border: 1px solid transparent;
  border-radius: 9px;
  background: rgba(255, 255, 255, 0.025);
  text-align: left;
  color: inherit;
  cursor: pointer;
}

.skill-picker__pick:hover {
  border-color: rgba(122, 162, 255, 0.3);
  background: rgba(122, 162, 255, 0.09);
}

.skill-picker__pick--active {
  border-color: rgba(122, 162, 255, 0.45);
  background: rgba(122, 162, 255, 0.14);
}

.skill-picker__name {
  font-size: 13px;
  color: var(--text);
}

.skill-picker__desc {
  font-size: 12px;
  line-height: 1.5;
  color: var(--text-faint);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
