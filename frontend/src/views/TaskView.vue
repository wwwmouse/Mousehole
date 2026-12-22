<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import AppIcon from '@/components/AppIcon.vue'
import ChatPanel from '@/components/ChatPanel.vue'
import EntityMenu from '@/components/EntityMenu.vue'
import FilePickerModal from '@/components/FilePickerModal.vue'
import FilePreviewModal from '@/components/FilePreviewModal.vue'
import LoadingState from '@/components/LoadingState.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import TaskInspectorPane, {
  type InspectorTab,
} from '@/components/task/TaskInspectorPane.vue'
import TaskSourcesPane from '@/components/task/TaskSourcesPane.vue'
import UrlImportModal from '@/components/UrlImportModal.vue'
import UiEmpty from '@/components/ui/UiEmpty.vue'
import UiSplitPane from '@/components/ui/UiSplitPane.vue'
import {
  deleteTask,
  getProject,
  getTask,
  getTaskFiles,
  listModels,
  listProjects,
  listTasks,
  removeTaskFileOverride,
  updateTask,
  updateTaskFile,
} from '@/api/endpoints'
import type {
  CitationSelection,
  FileItem,
  ModelInfo,
  Project,
  Task,
  TaskAvailableFile,
  TaskFileContext,
  TaskStatus,
  TaskUsage,
} from '@/api/types'
import { useAppStore } from '@/stores/app'
import { errorMessage, isNotFound } from '@/utils/errors'
import { taskStatusLabel } from '@/utils/format'
import { readPinnedProjects } from '@/utils/projectPins'
import {
  buildFileRows,
  filterFileRows,
  partitionTaskFiles,
  type FileFilter,
  type FileRow,
} from '@/utils/taskFiles'
import { buildTaskNavigation } from '@/utils/taskNav'

const route = useRoute()
const router = useRouter()
const app = useAppStore()

const taskId = computed(() => String(route.params.id ?? ''))

const task = ref<Task | null>(null)
const project = ref<Project | null>(null)
const fileContext = ref<TaskFileContext | null>(null)
const loading = ref(true)
const loadError = ref<string | null>(null)
const notFound = ref(false)

const sourcesOpen = ref(true)
const inspectorOpen = ref(true)
const inspectorWidth = ref(440)
const inspectorTab = ref<InspectorTab>('artifacts')
const artifactsRefreshKey = ref(0)
const highlightMessageId = ref<string | null>(null)
const statusDraft = ref<string>('active')
const statusUpdating = ref(false)

const pickerOpen = ref(false)
const urlImportOpen = ref(false)
const previewFile = ref<FileItem | null>(null)
const activeCitation = ref<CitationSelection | null>(null)
const fileActionBusy = ref<string | null>(null)
const addingFiles = ref(false)

const models = ref<ModelInfo[]>([])
const navTasks = ref<Task[]>([])
const navProjects = ref<Project[]>([])
const pinnedProjects = readPinnedProjects()
const modelSaving = ref(false)
const selectedModel = ref('')

const temperatureDraft = ref('')
const maxTokensDraft = ref('')
const paramsSaving = ref(false)

const statusOptions: { value: TaskStatus; label: string }[] = [
  { value: 'active', label: '进行中' },
  { value: 'completed', label: '已完成' },
  { value: 'archived', label: '已归档' },
]

const navigation = computed(() =>
  buildTaskNavigation(navTasks.value, navProjects.value, pinnedProjects),
)
const navGlobalTasks = computed(() => navigation.value.globalTasks)
const navProjectGroups = computed(() => navigation.value.projectGroups)

const filePartition = computed(() => partitionTaskFiles(fileContext.value))
const projectFiles = computed(() => filePartition.value.projectFiles)
const extraFiles = computed(() => filePartition.value.extraFiles)
const excludedFiles = computed(() => filePartition.value.excludedFiles)
const totalAvailable = computed(() => filePartition.value.totalAvailable)
const pickerExcludedIds = computed(() => filePartition.value.pickerExcludedIds)

const fileFilter = ref<FileFilter>('all')
const fileRows = computed<FileRow[]>(() => buildFileRows(filePartition.value))
const visibleFileRows = computed<FileRow[]>(() =>
  filterFileRows(fileRows.value, fileFilter.value),
)

const modelLabel = computed(() => {
  const current = task.value
  if (!current || !current.model_name) {
    const def = app.defaultModel
    return def?.provider && def?.model ? `默认 · ${def.provider} / ${def.model}` : '工作空间默认'
  }
  return current.model_provider
    ? `${current.model_provider} / ${current.model_name}`
    : current.model_name
})

const fileContextError = ref<string | null>(null)

async function handleFileAction(row: FileRow): Promise<void> {
  if (row.source === 'excluded') {
    await restoreFile(row.file)
    return
  }
  if (row.source === 'task_added') {
    await removeExtraFile(row.file)
    return
  }
  const item = projectFiles.value.find((entry) => entry.file.id === row.file.id)
  if (item) await excludeFile(item)
}

async function loadFileContext(): Promise<void> {
  const id = taskId.value
  if (!id) return
  fileContextError.value = null
  try {
    fileContext.value = await getTaskFiles(id)
  } catch (error) {
    fileContextError.value = errorMessage(error)
    fileContext.value = null
  }
}

async function load(): Promise<void> {
  loading.value = true
  loadError.value = null
  notFound.value = false
  fileContext.value = null
  project.value = null
  const id = taskId.value
  if (!id) {
    notFound.value = true
    loading.value = false
    return
  }
  try {
    const current = await getTask(id)
    task.value = current
    statusDraft.value = current.status
    syncSelectedModel()
    syncModelParams()
    const projectPromise = current.project_id
      ? getProject(current.project_id).catch(() => null)
      : Promise.resolve(null)
    const [projectResult] = await Promise.all([projectPromise, loadFileContext()])
    project.value = projectResult
  } catch (error) {
    if (isNotFound(error)) notFound.value = true
    else loadError.value = errorMessage(error)
  } finally {
    loading.value = false
  }
}

async function changeStatus(): Promise<void> {
  const current = task.value
  if (!current || statusDraft.value === current.status) return
  const previous = current.status
  statusUpdating.value = true
  try {
    task.value = await updateTask(current.id, { status: statusDraft.value as TaskStatus })
    statusDraft.value = task.value.status
    app.notify('success', `任务状态已更新为「${taskStatusLabel(task.value.status)}」`)
  } catch (error) {
    statusDraft.value = previous
    app.notifyError(error)
  } finally {
    statusUpdating.value = false
  }
}

async function excludeFile(item: TaskAvailableFile): Promise<void> {
  fileActionBusy.value = item.file.id
  try {
    await updateTaskFile(taskId.value, { file_id: item.file.id, action: 'exclude' })
    app.notify('success', `已排除「${item.file.filename}」`)
    await loadFileContext()
  } catch (error) {
    app.notifyError(error)
  } finally {
    fileActionBusy.value = null
  }
}

async function removeOverride(file: FileItem, message: string): Promise<void> {
  fileActionBusy.value = file.id
  try {
    await removeTaskFileOverride(taskId.value, file.id)
    app.notify('success', message)
    await loadFileContext()
  } catch (error) {
    app.notifyError(error)
  } finally {
    fileActionBusy.value = null
  }
}

async function restoreFile(file: FileItem): Promise<void> {
  await removeOverride(file, `已恢复「${file.filename}」`)
  fileFilter.value = 'all'
}

async function removeExtraFile(file: FileItem): Promise<void> {
  await removeOverride(file, `已移除额外引用「${file.filename}」`)
}

async function addExtraFiles(selected: FileItem[]): Promise<void> {
  if (selected.length === 0) return
  addingFiles.value = true
  let added = 0
  const failures: string[] = []
  for (const file of selected) {
    try {
      await updateTaskFile(taskId.value, { file_id: file.id, action: 'include' })
      added += 1
    } catch (error) {
      failures.push(`${file.filename}：${errorMessage(error)}`)
    }
  }
  pickerOpen.value = false
  addingFiles.value = false
  if (added > 0) {
    app.notify('success', `已添加 ${added} 个额外引用文件`)
    await loadFileContext()
  }
  for (const failure of failures) app.notify('error', failure)
}

const allProjects = ref<Project[]>([])
const bindingProjectId = ref('')
const binding = ref(false)

async function loadNavigation(): Promise<void> {
  try {
    const [taskList, projectList] = await Promise.all([
      listTasks({ limit: 200 }),
      listProjects({ limit: 200 }),
    ])
    navTasks.value = taskList
    navProjects.value = projectList
  } catch {
    navTasks.value = []
    navProjects.value = []
  }
}

async function loadProjects(): Promise<void> {
  try {
    const list = await listProjects({ limit: 200 })
    allProjects.value = list.filter((item) => item.status === 'active')
  } catch {
    allProjects.value = []
  }
}

async function renameTask(name: string): Promise<void> {
  const current = task.value
  if (!current) return
  try {
    task.value = await updateTask(current.id, { title: name })
    app.notify('success', '任务已重命名')
  } catch (error) {
    app.notifyError(error)
  }
}

async function toggleTaskArchive(): Promise<void> {
  const current = task.value
  if (!current) return
  const next: TaskStatus = current.status === 'archived' ? 'active' : 'archived'
  try {
    task.value = await updateTask(current.id, { status: next })
    statusDraft.value = task.value.status
    app.notify('success', next === 'archived' ? '任务已归档' : '任务已取消归档')
  } catch (error) {
    app.notifyError(error)
  }
}

async function removeTask(): Promise<void> {
  const current = task.value
  if (!current) return
  try {
    await deleteTask(current.id)
    app.notify('success', '任务已删除')
    if (project.value) void router.replace(`/projects/${project.value.id}`)
    else void router.replace('/')
  } catch (error) {
    app.notifyError(error)
  }
}

async function bindProject(): Promise<void> {
  const current = task.value
  if (!current || !bindingProjectId.value) return
  binding.value = true
  try {
    task.value = await updateTask(current.id, { project_id: bindingProjectId.value })
    await load()
    app.notify('success', '已绑定项目')
  } catch (error) {
    app.notifyError(error)
  } finally {
    binding.value = false
  }
}

function modelKey(provider: string, model: string): string {
  return `${provider}::${model}`
}

function syncSelectedModel(): void {
  const current = task.value
  if (current?.model_provider && current.model_name) {
    selectedModel.value = modelKey(current.model_provider, current.model_name)
  } else {
    selectedModel.value = ''
  }
}

async function loadModels(): Promise<void> {
  try {
    models.value = await listModels()
  } catch {
    models.value = []
  }
  syncSelectedModel()
}

async function changeModel(): Promise<void> {
  const current = task.value
  if (!current || !selectedModel.value) return
  const [provider, model] = selectedModel.value.split('::')
  modelSaving.value = true
  try {
    task.value = await updateTask(current.id, {
      model_provider: provider,
      model_name: model,
    })
    app.notify('success', `模型已切换为 ${provider} / ${model}`)
  } catch (error) {
    app.notifyError(error)
    syncSelectedModel()
  } finally {
    modelSaving.value = false
  }
}

function syncModelParams(): void {
  const current = task.value
  temperatureDraft.value = current?.temperature != null ? String(current.temperature) : ''
  maxTokensDraft.value = current?.max_tokens != null ? String(current.max_tokens) : ''
}

async function saveModelParams(): Promise<void> {
  const current = task.value
  if (!current) return
  const temperature = temperatureDraft.value.trim() === '' ? null : Number(temperatureDraft.value)
  const maxTokens = maxTokensDraft.value.trim() === '' ? null : Number(maxTokensDraft.value)
  if (temperature !== null && (Number.isNaN(temperature) || temperature < 0 || temperature > 2)) {
    app.notify('error', 'Temperature 需在 0 到 2 之间')
    return
  }
  if (maxTokens !== null && (!Number.isInteger(maxTokens) || maxTokens < 1 || maxTokens > 32000)) {
    app.notify('error', 'Max tokens 需为 1 到 32000 的整数')
    return
  }
  paramsSaving.value = true
  try {
    task.value = await updateTask(current.id, {
      temperature,
      max_tokens: maxTokens,
    })
    syncModelParams()
    app.notify('success', '模型参数已保存')
  } catch (error) {
    app.notifyError(error)
  } finally {
    paramsSaving.value = false
  }
}

function onUsageUpdated(usage: TaskUsage | null): void {
  if (task.value) task.value = { ...task.value, usage }
}

function openCitation(payload: CitationSelection): void {
  activeCitation.value = payload
}

async function onUrlImported(file: FileItem): Promise<void> {
  app.notify('success', `已导入网页并加入当前任务：「${file.filename}」`)
  await loadFileContext()
}

function openArtifactsInspector(): void {
  inspectorOpen.value = true
  inspectorTab.value = 'artifacts'
  artifactsRefreshKey.value += 1
}

function onArtifactsCreated(): void {
  artifactsRefreshKey.value += 1
}

async function openSourceMessage(messageId: string): Promise<void> {
  highlightMessageId.value = null
  await nextTick()
  highlightMessageId.value = messageId
}

function syncTabFromQuery(): void {
  const value = route.query.tab
  if (value === 'settings' || value === 'artifacts') {
    inspectorOpen.value = true
    inspectorTab.value = value
  }
}

watch(taskId, () => {
  syncTabFromQuery()
  void load()
  void loadNavigation()
})

onMounted(() => {
  syncTabFromQuery()
  void load()
  void loadProjects()
  void loadNavigation()
  void loadModels()
})
</script>

<template>
  <div class="bench">
    <div v-if="loading" class="bench-state">
      <LoadingState label="正在加载任务工作台…" />
    </div>

    <div v-else-if="notFound" class="bench-state">
      <UiEmpty icon="flag" title="任务不存在" description="该任务可能已被删除，或链接无效。">
        <template #actions>
          <RouterLink to="/" class="btn btn--secondary btn--sm">返回今日</RouterLink>
        </template>
      </UiEmpty>
    </div>

    <div v-else-if="loadError" class="bench-state">
      <div class="panel panel--error">
        <AppIcon name="alert" :size="16" />
        <div>
          <p class="panel--error__title">任务加载失败</p>
          <p class="panel--error__desc">{{ loadError }}</p>
        </div>
        <button type="button" class="btn btn--ghost btn--sm" @click="load">重试</button>
      </div>
    </div>

    <template v-else-if="task">
      <header class="bench-bar">
        <div class="bench-bar__left">
          <RouterLink
            :to="project ? `/projects/${project.id}` : '/tasks'"
            class="bench-back"
            :title="project ? `返回项目：${project.name}` : '返回全部任务'"
          >
            <AppIcon name="arrow-left" :size="14" />
            <span>{{ project ? project.name : '全局任务' }}</span>
          </RouterLink>
          <span class="bench-bar__sep" aria-hidden="true">/</span>
          <h1 class="bench-bar__title" :title="task.title">{{ task.title }}</h1>
          <StatusBadge :status="task.status" kind="task" />
          <span class="bench-bar__model num">{{ modelLabel }}</span>
        </div>

        <div class="bench-bar__right">
          <button
            type="button"
            class="bench-toggle"
            :class="{ 'bench-toggle--active': sourcesOpen }"
            title="切换左侧资料栏"
            @click="sourcesOpen = !sourcesOpen"
          >
            <AppIcon name="panel" :size="14" />
            <span>资料</span>
            <span class="num">{{ totalAvailable }}</span>
          </button>

          <button
            type="button"
            class="bench-toggle"
            :class="{ 'bench-toggle--active': inspectorOpen }"
            title="切换右侧检查器"
            @click="inspectorOpen = !inspectorOpen"
          >
            <AppIcon name="panel-right" :size="14" />
            <span>检查器</span>
          </button>

          <select
            v-model="statusDraft"
            class="select select--compact"
            :disabled="statusUpdating"
            aria-label="修改任务状态"
            @change="changeStatus"
          >
            <option v-for="option in statusOptions" :key="option.value" :value="option.value">
              {{ option.label }}
            </option>
          </select>

          <button
            type="button"
            class="bench-theme"
            aria-label="打开命令面板"
            title="打开命令面板 (Ctrl+K)"
            @click="app.openCommandPalette()"
          >
            <AppIcon name="search" :size="14" />
          </button>

          <button
            type="button"
            class="bench-theme"
            :aria-label="app.theme === 'light' ? '切换到暗色主题' : '切换到浅色主题'"
            :title="app.theme === 'light' ? '切换暗色' : '切换浅色'"
            @click="app.toggleTheme()"
          >
            <AppIcon :name="app.theme === 'light' ? 'moon' : 'sun'" :size="14" />
          </button>

          <EntityMenu
            :name="task.title"
            kind="task"
            :archived="task.status === 'archived'"
            @rename="renameTask"
            @toggle-archive="toggleTaskArchive"
            @remove="removeTask"
          />
        </div>
      </header>

      <div class="bench-body">
        <TaskSourcesPane
          v-if="sourcesOpen"
          :task="task"
          :project="project"
          :total-available="totalAvailable"
          :project-count="projectFiles.length"
          :extra-count="extraFiles.length"
          :excluded-count="excludedFiles.length"
          :file-filter="fileFilter"
          :visible-file-rows="visibleFileRows"
          :file-context-error="fileContextError"
          :file-action-busy="fileActionBusy"
          :adding-files="addingFiles"
          :nav-global-tasks="navGlobalTasks"
          :nav-project-groups="navProjectGroups"
          @update:file-filter="fileFilter = $event"
          @open-picker="pickerOpen = true"
          @open-url-import="urlImportOpen = true"
          @retry-files="loadFileContext"
          @preview-file="previewFile = $event"
          @file-action="handleFileAction"
        />

        <div class="bench-split">
          <UiSplitPane
            v-model="inspectorWidth"
            side="right"
            :min="300"
            :max="560"
            :collapsed="!inspectorOpen"
          >
            <template #primary>
              <div class="bench-chat">
                <ChatPanel
                  :task-id="task.id"
                  :has-model="models.length > 0"
                  :task="task"
                  :models="models"
                  :highlight-message-id="highlightMessageId"
                  @usage-updated="onUsageUpdated"
                  @task-updated="task = $event"
                  @open-artifacts="openArtifactsInspector"
                  @artifacts-created="onArtifactsCreated"
                  @open-citation="openCitation"
                />
              </div>
            </template>

            <template #secondary>
              <TaskInspectorPane
                v-model:active-tab="inspectorTab"
                v-model:binding-project-id="bindingProjectId"
                v-model:selected-model="selectedModel"
                v-model:temperature-draft="temperatureDraft"
                v-model:max-tokens-draft="maxTokensDraft"
                :task="task"
                :project="project"
                :all-projects="allProjects"
                :binding="binding"
                :models="models"
                :model-saving="modelSaving"
                :params-saving="paramsSaving"
                :artifacts-refresh-key="artifactsRefreshKey"
                @bind-project="bindProject"
                @change-model="changeModel"
                @save-params="saveModelParams"
                @open-source-message="openSourceMessage"
                @open-citation="openCitation"
              />
            </template>
          </UiSplitPane>
        </div>
      </div>

      <FilePreviewModal
        :file-id="previewFile?.id ?? null"
        @close="previewFile = null"
      />

      <FilePreviewModal
        :file-id="activeCitation?.citation.file_id ?? null"
        :page="activeCitation?.citation.page_no"
        :chunk-id="activeCitation?.citation.chunk_id ?? null"
        :heading-path="activeCitation?.citation.heading_path ?? null"
        :source-id="activeCitation?.citation.source_id ?? null"
        :quote="activeCitation?.quote ?? null"
        @close="activeCitation = null"
      />

      <FilePickerModal
        :open="pickerOpen"
        :exclude-ids="pickerExcludedIds"
        title="添加额外引用文件"
        description="从资料库选择文件加入当前任务的可用上下文。"
        confirm-label="添加引用"
        @close="pickerOpen = false"
        @selected="addExtraFiles"
      />

      <UrlImportModal
        :open="urlImportOpen"
        :task-id="task.id"
        @close="urlImportOpen = false"
        @imported="onUrlImported"
      />
    </template>
  </div>
</template>

<style scoped>
.bench {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
  overflow: hidden;
}

.bench-state {
  flex: 1;
  display: grid;
  place-items: center;
  padding: var(--space-8);
}

.bench-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-4);
  height: var(--topbar-height);
  padding: 0 var(--space-4);
  flex-shrink: 0;
  border-bottom: 1px solid var(--rule);
  background: var(--bg-paper);
}

.bench-bar__left,
.bench-bar__right {
  display: flex;
  align-items: center;
  gap: 9px;
  min-width: 0;
}

.bench-back {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 4px 8px;
  margin-left: -4px;
  border-radius: var(--radius-xs);
  color: var(--text-muted);
  font-size: var(--text-sm);
  white-space: nowrap;
  transition:
    background-color var(--dur-1) var(--ease-soft),
    color var(--dur-1) var(--ease-soft);
}

.bench-back:hover {
  background: var(--bg-hover);
  color: var(--text);
}

.bench-bar__sep {
  color: var(--text-faint);
}

.bench-bar__title {
  margin: 0;
  font-size: var(--text-md);
  font-weight: 600;
  color: var(--text);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.bench-bar__model {
  padding: 3px 9px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-pill);
  background: var(--bg-subtle);
  font-size: var(--text-xs);
  color: var(--text-muted);
  white-space: nowrap;
}

.bench-toggle {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 31px;
  padding: 0 10px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--text-muted);
  font-size: var(--text-xs);
  font-weight: 500;
  cursor: pointer;
  transition:
    border-color var(--dur-1) var(--ease-soft),
    background-color var(--dur-1) var(--ease-soft),
    color var(--dur-1) var(--ease-soft);
}

.bench-toggle:hover {
  border-color: var(--rule-strong);
  background: var(--bg-hover);
  color: var(--text);
}

.bench-toggle--active {
  border-color: var(--accent-border);
  background: var(--accent-soft);
  color: var(--accent);
}

.bench-theme {
  display: grid;
  place-items: center;
  width: 31px;
  height: 31px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--text-muted);
  cursor: pointer;
  transition:
    border-color var(--dur-1) var(--ease-soft),
    background-color var(--dur-1) var(--ease-soft),
    color var(--dur-1) var(--ease-soft);
}

.bench-theme:hover {
  border-color: var(--rule-strong);
  background: var(--bg-hover);
  color: var(--accent);
}

.bench-body {
  flex: 1;
  min-height: 0;
  display: flex;
  overflow: hidden;
}

.bench-split {
  flex: 1;
  min-width: 0;
  min-height: 0;
  overflow: hidden;
  display: flex;
}

.bench-chat {
  flex: 1;
  min-height: 0;
  overflow: hidden;
  display: flex;
  flex-direction: column;
  background: var(--bg);
}
</style>
