<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRouter } from 'vue-router'

import AppIcon from '@/components/AppIcon.vue'
import ChatComposer from '@/components/chat/ChatComposer.vue'
import ChatMessageList from '@/components/chat/ChatMessageList.vue'
import { useChatStream } from '@/composables/useChatStream'
import type { ChatStreamDone } from '@/api/chat'
import {
  createArtifactFromMessage,
  decideToolApproval,
  getArtifact,
  listMcpServers,
  listSkills,
  listTaskMessages,
  removeTaskFileOverride,
  setConversationContext,
  uploadTaskTemporaryFile,
} from '@/api/endpoints'
import type {
  Artifact,
  ChatMessage,
  CitationSelection,
  McpServer,
  ModelInfo,
  Skill,
  Task,
  TaskAvailableFile,
  TaskUsage,
} from '@/api/types'
import { useAppStore } from '@/stores/app'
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
  'artifacts-created': []
  'open-citation': [payload: CitationSelection]
}>()

const app = useAppStore()
const router = useRouter()
let unmounted = false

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
const messageListRef = ref<InstanceType<typeof ChatMessageList> | null>(null)
const composerRef = ref<InstanceType<typeof ChatComposer> | null>(null)

const uploading = ref(false)
const extraFiles = ref<TaskAvailableFile[]>([])
const librarySkills = ref<Skill[]>([])
const skillPickerOpen = ref(false)
const selectedSkill = ref<Skill | null>(null)
const selectedSkillId = computed(() => selectedSkill.value?.id ?? '')
const turnArtifacts = ref<Artifact[]>([])
const mcpServers = ref<McpServer[]>([])
const selectedMcpIds = ref<string[]>([])
const resolvingApprovalId = ref<string | null>(null)

const {
  sending,
  elapsed,
  thinking,
  streamText,
  streamBlocks,
  toolEvents,
  approvals,
  hasPendingApproval,
  error: streamError,
  begin: beginStream,
  setError: setStreamError,
  run: runStream,
  stop: stopStream,
  dispose: disposeStream,
} = useChatStream({ onDone: handleStreamDone })

// 分隔线插在第一条「模型仍能读取」的消息之前；如果没有这样的消息，
// 就放在最后一条历史消息之后。
const contextDividerIndex = computed(() => {
  if (contextStartSequence.value == null) return -1
  const boundary = contextStartSequence.value
  const index = messages.value.findIndex((item) => item.sequence >= boundary)
  return index === -1 ? messages.value.length : index
})

function handleStreamDone(data: ChatStreamDone): void {
  if (unmounted) return
  taskUsage.value = data.task_usage as TaskUsage | null
  if (data.artifacts.length) {
    emit('artifacts-created')
    void loadTurnArtifacts(data.artifacts)
  }
}

function scrollToBottom(force = false): Promise<void> {
  return messageListRef.value?.scrollToBottom(force) ?? Promise.resolve()
}

function confirmLeaveIfStreaming(): boolean {
  if (!sending.value && !hasPendingApproval.value) return true
  const prompt = hasPendingApproval.value
    ? '当前有等待人工审批的外部工具调用，离开页面将中止本次对话，确定要离开吗？'
    : '当前正在生成回复，离开页面将中止本次对话，确定要离开吗？'
  const confirmed = typeof window === 'undefined' ? true : window.confirm(prompt)
  if (confirmed) {
    stopStream()
  }
  return confirmed
}

onBeforeRouteLeave(() => confirmLeaveIfStreaming())
onBeforeRouteUpdate((to, from) => {
  if (to.params.id !== from.params.id) return confirmLeaveIfStreaming()
  return true
})

// Keep the in-flight assistant bubble pinned to the bottom while the stream
// updates text / thinking state / tool events, and drive the ambient live beam.
watch(sending, (active) => {
  app.setAiActivity(active)
})

function handleBeforeUnload(event: BeforeUnloadEvent): void {
  if (!hasPendingApproval.value) return
  event.preventDefault()
  event.returnValue = ''
}

watch(hasPendingApproval, (pending) => {
  if (typeof window === 'undefined') return
  if (pending) {
    window.addEventListener('beforeunload', handleBeforeUnload)
  } else {
    window.removeEventListener('beforeunload', handleBeforeUnload)
  }
})

watch([streamText, streamBlocks, thinking, toolEvents, approvals], () => {
  if (sending.value) void scrollToBottom()
})

watch(
  () => props.highlightMessageId,
  (id) => {
    if (id) void messageListRef.value?.scrollToMessage(id)
  },
)

async function load(): Promise<void> {
  if (unmounted) return
  const targetTaskId = props.taskId
  loading.value = true
  loadError.value = null
  try {
    const data = await listTaskMessages(targetTaskId)
    if (unmounted || props.taskId !== targetTaskId) return
    messages.value = data.messages
    taskUsage.value = data.task_usage
    contextCleared.value = Boolean(data.context_cleared)
    contextStartSequence.value = data.context_start_sequence ?? null
    if (props.highlightMessageId) {
      void messageListRef.value?.scrollToMessage(props.highlightMessageId)
    }
    emit('usage-updated', data.task_usage)
    await scrollToBottom(true)
  } catch (error) {
    if (unmounted || props.taskId !== targetTaskId) return
    loadError.value = errorMessage(error)
  } finally {
    if (!unmounted && props.taskId === targetTaskId) {
      // Flip loading before scrolling: the thread only grows to full height once
      // the messages render, so an earlier scroll would land on the spinner.
      loading.value = false
      await nextTick()
      if (!unmounted) void scrollToBottom(true)
    }
  }
}

async function toggleContext(): Promise<void> {
  if (clearingContext.value) return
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

async function handleFileUpload(file: File): Promise<void> {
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
}

function clearSelectedSkill(): void {
  selectedSkill.value = null
}

function goSkillLibrary(): void {
  void router.push('/skills')
}

function goToolsLibrary(): void {
  void router.push('/tools')
}

async function loadMcpServers(): Promise<void> {
  try {
    const all = await listMcpServers()
    const usable = all.filter((s) => s.enabled && s.enabled_tool_count > 0)
    mcpServers.value = usable
    selectedMcpIds.value = usable.map((s) => s.id)
  } catch {
    mcpServers.value = []
    selectedMcpIds.value = []
  }
}

async function handleResolveApproval(approvalId: string, approved: boolean): Promise<void> {
  if (resolvingApprovalId.value) return
  resolvingApprovalId.value = approvalId
  try {
    await decideToolApproval(props.taskId, approvalId, approved)
  } catch (error) {
    app.notifyError(error)
  } finally {
    resolvingApprovalId.value = null
  }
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

async function handleSaveMessageArtifact(message: ChatMessage): Promise<void> {
  try {
    const artifact = await createArtifactFromMessage(props.taskId, {
      message_id: message.id,
    })
    emit('artifacts-created')
    turnArtifacts.value = [artifact]
    app.notify('success', `已存为成果「${artifact.title}」v${artifact.version}`)
  } catch (error) {
    app.notifyError(error)
  }
}

async function handleQuickSendSkill(): Promise<void> {
  if (!selectedSkill.value || sending.value) return
  mode.value = 'work'
  if (!input.value.trim()) {
    input.value = `请使用「${selectedSkill.value.name}」处理当前任务资料，并调用 save_artifact 将最终成果保存为 Markdown 文档。`
  }
  await send()
}

async function send(): Promise<void> {
  const content = input.value.trim()
  if (!content || sending.value) return
  if (!props.hasModel) {
    setStreamError(
      '尚未配置可用模型：请先在「设置」中配置模型供应商（如 DeepSeek API Key 或启用 Ollama）。',
    )
    return
  }

  input.value = ''
  composerRef.value?.resetHeight()
  composerRef.value?.closeMenus()
  turnArtifacts.value = []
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
  await scrollToBottom(true)

  const outcome = await runStream(props.taskId, {
    content,
    skill_id: skillId,
    file_ids: attachmentIds.length ? attachmentIds : undefined,
    mode: mode.value,
    mcp_server_ids: mode.value === 'work' ? selectedMcpIds.value : undefined,
  })
  if (unmounted) return
  if (outcome === 'aborted') app.notify('info', '已停止生成')
  await load()
  if (unmounted) return
  // 临时文件仅用于刚发送的这一轮，不再写入 Task 可用上下文。
  extraFiles.value = []
  if (outcome === 'error') app.notify('error', '对话未完成，请查看错误信息')
}

onMounted(() => {
  void load()
  void loadMcpServers()
})

onBeforeUnmount(() => {
  unmounted = true
  if (typeof window !== 'undefined') {
    window.removeEventListener('beforeunload', handleBeforeUnload)
  }
  app.setAiActivity(false)
  disposeStream()
})
</script>

<template>
  <section class="chat-panel">
    <div
      v-if="(taskUsage && taskUsage.total_tokens) || (messages.length && !contextCleared)"
      class="chat-telemetry"
    >
      <div v-if="taskUsage && taskUsage.total_tokens" class="chat-usage">
        <span class="chat-usage__total">
          累计 <strong>{{ taskUsage.total_tokens }}</strong> tokens
        </span>
        <span class="chat-usage__detail">
          ({{ taskUsage.prompt_tokens ?? 0 }} ↑ · {{ taskUsage.completion_tokens ?? 0 }} ↓)
        </span>
      </div>
      <span v-else class="chat-telemetry__hint">已开启对话上下文</span>

      <button
        v-if="messages.length && !contextCleared"
        type="button"
        class="chat-telemetry__action"
        :disabled="clearingContext"
        title="清空上下文以减轻 token 压力；历史消息仍会保留"
        @click="toggleContext"
      >
        {{ clearingContext ? '处理中…' : '清空上下文' }}
      </button>
    </div>

    <div
      v-if="messages.length && contextCleared"
      class="chat-context chat-context--cleared"
    >
      <span class="chat-context__text">
        已清空上下文：模型不会读取此前的消息，历史仍可查看。
      </span>
      <button
        type="button"
        class="btn btn--ghost btn--sm"
        :disabled="clearingContext"
        @click="toggleContext"
      >
        恢复完整上下文
      </button>
    </div>

    <div v-if="!hasModel" class="notice notice--warning chat-no-model">
      <AppIcon name="alert" :size="15" />
      <span class="chat-no-model__text">
        尚未配置可用模型：请先在「设置」中配置模型供应商（支持 DeepSeek / OpenAI / 硅基流动等云端接口或本地 Ollama）。
      </span>
      <RouterLink to="/settings" class="btn btn--ghost btn--sm chat-no-model__action">
        前往设置
      </RouterLink>
    </div>

    <ChatMessageList
      ref="messageListRef"
      :messages="messages"
      :loading="loading"
      :load-error="loadError"
      :sending="sending"
      :elapsed="elapsed"
      :thinking="thinking"
      :stream-text="streamText"
      :stream-blocks="streamBlocks"
      :tool-events="toolEvents"
      :approvals="approvals"
      :resolving-approval-id="resolvingApprovalId"
      :context-divider-index="contextDividerIndex"
      @retry="load"
      @open-citation="emit('open-citation', $event)"
      @resolve-approval="handleResolveApproval"
      @save-artifact="handleSaveMessageArtifact"
      @notify-info="app.notify('info', $event)"
    />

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

    <ChatComposer
      ref="composerRef"
      v-model:input="input"
      v-model:mode="mode"
      v-model:skill-picker-open="skillPickerOpen"
      :has-model="hasModel"
      :sending="sending"
      :uploading="uploading"
      :task="task"
      :models="models"
      :extra-files="extraFiles"
      :selected-skill="selectedSkill"
      :library-skills="librarySkills"
      :mcp-servers="mcpServers"
      v-model:selected-mcp-ids="selectedMcpIds"
      @send="send"
      @quick-send-skill="handleQuickSendSkill"
      @stop="stopStream"
      @upload-file="handleFileUpload"
      @remove-extra="removeExtra"
      @open-skill-picker="openSkillPicker"
      @choose-skill="chooseSkill"
      @clear-skill="clearSelectedSkill"
      @go-skill-library="goSkillLibrary"
      @go-tools-library="goToolsLibrary"
      @task-updated="emit('task-updated', $event)"
      @notify-error="app.notify('error', $event)"
    />
  </section>
</template>

<style scoped>
.chat-panel {
  display: flex;
  flex-direction: column;
  gap: 10px;
  height: 100%;
  min-height: 0;
  overflow: hidden;
  padding: 12px 20px 14px;
}

.chat-panel > .notice {
  flex-shrink: 0;
}

.chat-telemetry {
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  max-width: 780px;
  width: 100%;
  min-height: 28px;
  margin: 0 auto;
  padding: 0 2px 6px;
  border-bottom: 1px solid var(--rule);
}

.chat-usage {
  display: inline-flex;
  align-items: baseline;
  gap: 8px;
}

.chat-usage__total {
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.chat-usage__total strong {
  font-family: var(--font-mono);
  color: var(--accent);
  font-weight: 600;
}

.chat-usage__detail {
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--text-faint);
}

.chat-telemetry__hint {
  font-size: var(--text-xs);
  color: var(--text-faint);
}

.chat-telemetry__action {
  padding: 2px 8px;
  border: 0;
  border-radius: var(--radius-xs);
  background: transparent;
  color: var(--text-muted);
  font-size: var(--text-xs);
  cursor: pointer;
  transition:
    background-color var(--dur-1) var(--ease-soft),
    color var(--dur-1) var(--ease-soft);
}

.chat-telemetry__action:hover:not(:disabled) {
  background: var(--bg-hover);
  color: var(--text);
}

.chat-telemetry__action:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

.chat-context {
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  max-width: 780px;
  width: 100%;
  margin: 0 auto;
  padding: 7px 10px 7px 12px;
  border: 1px solid var(--warning-border);
  border-left: 3px solid var(--warning);
  border-radius: var(--radius-sm);
  background: var(--warning-soft);
}

.chat-context__text {
  font-size: var(--text-xs);
  line-height: 1.5;
  color: var(--text-secondary);
}

.artifact-receipt {
  flex-shrink: 0;
  display: flex;
  align-items: center;
  gap: 12px;
  max-width: 780px;
  width: 100%;
  margin: 2px auto 0;
  padding: 10px 14px;
  border: 1px solid var(--tone-emerald-border);
  border-radius: var(--radius);
  background: var(--tone-emerald-soft);
}

.artifact-receipt__icon {
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  flex-shrink: 0;
  border-radius: var(--radius-sm);
  background: var(--bg-paper);
  color: var(--tone-emerald);
  box-shadow: var(--shadow-xs);
}

.artifact-receipt__body {
  min-width: 0;
  flex: 1;
}

.artifact-receipt__title {
  margin: 0;
  font-size: var(--text-sm);
  font-weight: 600;
  color: var(--text);
}

.artifact-receipt__meta {
  margin: 2px 0 0;
  font-size: var(--text-xs);
  color: var(--text-secondary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.chat-error {
  flex-shrink: 0;
  max-width: 780px;
  width: 100%;
  margin: 2px auto 0;
}

.chat-no-model {
  align-items: center;
}

.chat-no-model__text {
  flex: 1;
  min-width: 0;
}

.chat-no-model__action {
  flex-shrink: 0;
}
</style>
