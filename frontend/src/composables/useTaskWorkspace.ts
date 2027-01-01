import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import type { InspectorTab } from '@/components/task/TaskInspectorPane.vue'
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

export function useTaskWorkspace() {
  const route = useRoute()
  const router = useRouter()
  const app = useAppStore()

  const taskId = computed(() => String(route.params.id ?? ''))

  const task = ref<Task | null>(null)
  const project = ref<Project | null>(null)
  const fileContext = ref<TaskFileContext | null>(null)
  const fileContextError = ref<string | null>(null)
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

  const allProjects = ref<Project[]>([])
  const bindingProjectId = ref('')
  const binding = ref(false)

  let loadSeq = 0
  let fileCtxSeq = 0
  let navSeq = 0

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

  function syncModelParams(): void {
    const current = task.value
    temperatureDraft.value = current?.temperature != null ? String(current.temperature) : ''
    maxTokensDraft.value = current?.max_tokens != null ? String(current.max_tokens) : ''
  }

  async function loadFileContext(targetId = taskId.value): Promise<void> {
    if (!targetId) return
    const seq = ++fileCtxSeq
    fileContextError.value = null
    try {
      const result = await getTaskFiles(targetId)
      if (seq !== fileCtxSeq || targetId !== taskId.value) return
      fileContext.value = result
    } catch (error) {
      if (seq !== fileCtxSeq || targetId !== taskId.value) return
      fileContextError.value = errorMessage(error)
      fileContext.value = null
    }
  }

  async function load(): Promise<void> {
    const seq = ++loadSeq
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
      if (seq !== loadSeq || id !== taskId.value) return
      task.value = current
      statusDraft.value = current.status
      syncSelectedModel()
      syncModelParams()
      const projectPromise = current.project_id
        ? getProject(current.project_id).catch(() => null)
        : Promise.resolve(null)
      const [projectResult] = await Promise.all([projectPromise, loadFileContext(id)])
      if (seq !== loadSeq || id !== taskId.value) return
      project.value = projectResult
    } catch (error) {
      if (seq !== loadSeq || id !== taskId.value) return
      if (isNotFound(error)) notFound.value = true
      else loadError.value = errorMessage(error)
    } finally {
      if (seq === loadSeq) {
        loading.value = false
      }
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
    const targetTaskId = taskId.value
    if (!targetTaskId) return
    fileActionBusy.value = item.file.id
    try {
      await updateTaskFile(targetTaskId, { file_id: item.file.id, action: 'exclude' })
      app.notify('success', `已排除「${item.file.filename}」`)
      if (taskId.value === targetTaskId) await loadFileContext(targetTaskId)
    } catch (error) {
      app.notifyError(error)
    } finally {
      fileActionBusy.value = null
    }
  }

  async function removeOverride(file: FileItem, message: string): Promise<void> {
    const targetTaskId = taskId.value
    if (!targetTaskId) return
    fileActionBusy.value = file.id
    try {
      await removeTaskFileOverride(targetTaskId, file.id)
      app.notify('success', message)
      if (taskId.value === targetTaskId) await loadFileContext(targetTaskId)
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

  async function addExtraFiles(selected: FileItem[]): Promise<void> {
    const targetTaskId = taskId.value
    if (selected.length === 0 || !targetTaskId) return
    addingFiles.value = true
    let added = 0
    const failures: string[] = []
    for (const file of selected) {
      try {
        await updateTaskFile(targetTaskId, { file_id: file.id, action: 'include' })
        added += 1
      } catch (error) {
        failures.push(`${file.filename}：${errorMessage(error)}`)
      }
    }
    pickerOpen.value = false
    addingFiles.value = false
    if (added > 0) {
      app.notify('success', `已添加 ${added} 个额外引用文件`)
      if (taskId.value === targetTaskId) await loadFileContext(targetTaskId)
    }
    for (const failure of failures) app.notify('error', failure)
  }

  async function loadNavigation(): Promise<void> {
    const seq = ++navSeq
    try {
      const [taskList, projectList] = await Promise.all([
        listTasks({ limit: 200 }),
        listProjects({ limit: 200 }),
      ])
      if (seq !== navSeq) return
      navTasks.value = taskList
      navProjects.value = projectList
      allProjects.value = projectList.filter((item) => item.status === 'active')
    } catch {
      if (seq !== navSeq) return
      navTasks.value = []
      navProjects.value = []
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
    if (!current) return
    modelSaving.value = true
    try {
      if (!selectedModel.value) {
        task.value = await updateTask(current.id, {
          model_provider: null,
          model_name: null,
        })
        app.notify('success', '模型已恢复为工作空间默认')
      } else {
        const [provider, model] = selectedModel.value.split('::')
        task.value = await updateTask(current.id, {
          model_provider: provider,
          model_name: model,
        })
        app.notify('success', `模型已切换为 ${provider} / ${model}`)
      }
    } catch (error) {
      app.notifyError(error)
      syncSelectedModel()
    } finally {
      modelSaving.value = false
    }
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
    void loadNavigation()
    void loadModels()
  })

  return {
    app,
    task,
    project,
    loading,
    loadError,
    notFound,
    sourcesOpen,
    inspectorOpen,
    inspectorWidth,
    inspectorTab,
    artifactsRefreshKey,
    highlightMessageId,
    statusDraft,
    statusUpdating,
    statusOptions,
    pickerOpen,
    urlImportOpen,
    previewFile,
    activeCitation,
    fileActionBusy,
    addingFiles,
    models,
    navGlobalTasks,
    navProjectGroups,
    modelSaving,
    selectedModel,
    temperatureDraft,
    maxTokensDraft,
    paramsSaving,
    allProjects,
    bindingProjectId,
    binding,
    projectFiles,
    extraFiles,
    excludedFiles,
    totalAvailable,
    pickerExcludedIds,
    fileFilter,
    visibleFileRows,
    fileContextError,
    modelLabel,
    load,
    loadFileContext,
    changeStatus,
    handleFileAction,
    addExtraFiles,
    renameTask,
    toggleTaskArchive,
    removeTask,
    bindProject,
    changeModel,
    saveModelParams,
    onUsageUpdated,
    openCitation,
    onUrlImported,
    openArtifactsInspector,
    onArtifactsCreated,
    openSourceMessage,
  }
}
