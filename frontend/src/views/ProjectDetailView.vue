<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import AppIcon from '@/components/AppIcon.vue'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import EntityMenu from '@/components/EntityMenu.vue'
import FilePickerModal from '@/components/FilePickerModal.vue'
import FilePreviewModal from '@/components/FilePreviewModal.vue'
import LoadingState from '@/components/LoadingState.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiEmpty from '@/components/ui/UiEmpty.vue'
import UiTable, { type UiTableColumn } from '@/components/ui/UiTable.vue'
import UiTabs, { type UiTabItem } from '@/components/ui/UiTabs.vue'
import {
  addProjectFile,
  createTask,
  deleteProject,
  deleteTask,
  exportProjectArchive,
  getProject,
  listProjectArtifactSeries,
  listProjectFiles,
  listTasks,
  removeProjectFile,
  updateProject,
  updateTask,
  uploadProjectFile,
} from '@/api/endpoints'
import type { ArtifactSeries, FileItem, Project, ProjectFile, Task } from '@/api/types'
import { useAppStore } from '@/stores/app'
import { errorMessage, isNotFound } from '@/utils/errors'
import { SUPPORTED_FILE_ACCEPT } from '@/utils/fileTypes'
import {
  fileTypeLabel,
  formatBytes,
  formatRelative,
  formatShortDate,
} from '@/utils/format'

type TabKey = 'timeline' | 'tasks' | 'files' | 'artifacts'

interface TimelineItem {
  id: string
  kind: 'task' | 'file' | 'artifact'
  title: string
  meta: string
  time: string
  onOpen: () => void
}

const route = useRoute()
const router = useRouter()
const app = useAppStore()

const projectId = computed(() => String(route.params.id ?? ''))

const project = ref<Project | null>(null)
const files = ref<ProjectFile[]>([])
const tasks = ref<Task[]>([])
const seriesList = ref<ArtifactSeries[]>([])
const loading = ref(true)
const loadError = ref<string | null>(null)
const notFound = ref(false)

const activeTab = ref<TabKey>('timeline')
const pickerOpen = ref(false)
const addingFiles = ref(false)
const exporting = ref(false)
const uploadInput = ref<HTMLInputElement | null>(null)

const removeTarget = ref<ProjectFile | null>(null)
const removeBusy = ref(false)
const previewFile = ref<FileItem | null>(null)
const previewTab = ref<'content' | 'chunks'>('content')

const tabItems = computed<UiTabItem[]>(() => [
  { id: 'timeline', label: '档案时间线' },
  { id: 'tasks', label: '任务', count: tasks.value.length },
  { id: 'files', label: '资料', count: files.value.length },
  { id: 'artifacts', label: '成果', count: seriesList.value.length },
])

const taskColumns: UiTableColumn[] = [
  { key: 'title', label: '任务' },
  { key: 'status', label: '状态', width: '96px' },
  { key: 'updated_at', label: '最近活动', width: '120px', align: 'right', mono: true },
  { key: 'actions', label: '', width: '48px', align: 'right' },
]

const fileColumns: UiTableColumn[] = [
  { key: 'filename', label: '文件名' },
  { key: 'scope', label: '来源', width: '104px' },
  { key: 'size', label: '大小', width: '92px', align: 'right', mono: true },
  { key: 'actions', label: '', width: '140px', align: 'right' },
]

const artifactColumns: UiTableColumn[] = [
  { key: 'title', label: '成果系列' },
  { key: 'task', label: '所属任务', width: '180px' },
  { key: 'updated_at', label: '更新时间', width: '120px', align: 'right', mono: true },
]

const excludedFileIds = computed(() => files.value.map((item) => item.file.id))

const timeline = computed<TimelineItem[]>(() => {
  const items: TimelineItem[] = []
  for (const t of tasks.value) {
    items.push({
      id: `task-${t.id}`,
      kind: 'task',
      title: t.title,
      meta: t.status === 'completed' ? '已完成任务' : '进行中任务',
      time: t.last_message_at || t.updated_at,
      onOpen: () => void router.push({ name: 'task', params: { id: t.id } }),
    })
  }
  for (const pf of files.value) {
    items.push({
      id: `file-${pf.file.id}`,
      kind: 'file',
      title: pf.file.filename,
      meta: `${fileTypeLabel(pf.file.file_type)} · ${formatBytes(pf.file.size)}${pf.file.owner_project_id ? ' · 项目私有' : ''}`,
      time: pf.added_at,
      onOpen: () => {
        previewTab.value = 'content'
        previewFile.value = pf.file
      },
    })
  }
  for (const s of seriesList.value) {
    items.push({
      id: `art-${s.id}`,
      kind: 'artifact',
      title: s.title,
      meta: taskTitle(s.task_id),
      time: s.updated_at,
      onOpen: () =>
        void router.push({
          name: 'task',
          params: { id: s.task_id },
          query: { tab: 'artifacts' },
        }),
    })
  }
  return items.sort((a, b) => b.time.localeCompare(a.time))
})

const removeFileMessage = computed(() => {
  const file = removeTarget.value?.file
  if (!file) return ''
  if (file.owner_project_id) {
    return `确定从项目中移除「${file.filename}」吗？\n\n这是项目私有文件，未被历史执行引用时会被一并删除。`
  }
  return `确定从项目中移除「${file.filename}」吗？\n\n仅解除项目引用，不会删除资料库中的原始文件。`
})

function taskTitle(taskId: string): string {
  return tasks.value.find((item) => item.id === taskId)?.title ?? '未知任务'
}

function openChunks(file: FileItem): void {
  previewTab.value = 'chunks'
  previewFile.value = file
}

async function load(): Promise<void> {
  loading.value = true
  loadError.value = null
  notFound.value = false
  const id = projectId.value
  if (!id) {
    notFound.value = true
    loading.value = false
    return
  }
  try {
    const [projectResult, fileResult, taskResult, seriesResult] = await Promise.all([
      getProject(id),
      listProjectFiles(id),
      listTasks({ project_id: id, limit: 200 }),
      listProjectArtifactSeries(id),
    ])
    project.value = projectResult
    files.value = fileResult
    tasks.value = taskResult
    seriesList.value = seriesResult
  } catch (error) {
    if (isNotFound(error)) notFound.value = true
    else loadError.value = errorMessage(error)
  } finally {
    loading.value = false
  }
}

async function reloadFiles(): Promise<void> {
  if (!project.value) return
  try {
    files.value = await listProjectFiles(project.value.id)
  } catch (error) {
    app.notifyError(error)
  }
}

async function addFiles(selected: FileItem[]): Promise<void> {
  if (!project.value || selected.length === 0) return
  addingFiles.value = true
  let added = 0
  for (const file of selected) {
    try {
      await addProjectFile(project.value.id, file.id)
      added += 1
    } catch (error) {
      app.notify('error', `${file.filename}：${errorMessage(error)}`)
    }
  }
  pickerOpen.value = false
  addingFiles.value = false
  if (added > 0) {
    app.notify('success', `已关联 ${added} 个文件`)
    await reloadFiles()
  }
}

async function uploadLocalFiles(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const selected = Array.from(input.files ?? [])
  input.value = ''
  if (!project.value || selected.length === 0) return
  addingFiles.value = true
  let added = 0
  for (const file of selected) {
    try {
      await uploadProjectFile(project.value.id, file)
      added += 1
    } catch (error) {
      app.notify('error', `${file.name}：${errorMessage(error)}`)
    }
  }
  addingFiles.value = false
  if (added > 0) {
    app.notify('success', `已上传 ${added} 个项目私有文件`)
    await reloadFiles()
  }
}

async function confirmRemoveFile(): Promise<void> {
  const target = removeTarget.value
  if (!project.value || !target) return
  removeBusy.value = true
  try {
    await removeProjectFile(project.value.id, target.file.id)
    app.notify('success', `已移除「${target.file.filename}」`)
    removeTarget.value = null
    await reloadFiles()
  } catch (error) {
    app.notifyError(error)
  } finally {
    removeBusy.value = false
  }
}

async function createProjectTask(): Promise<void> {
  if (!project.value) return
  try {
    const created = await createTask({
      project_id: project.value.id,
      title: `${project.value.name}-task${tasks.value.length + 1}`,
    })
    app.notify('success', `已创建任务「${created.title}」`)
    void router.push({ name: 'task', params: { id: created.id } })
  } catch (error) {
    app.notifyError(error)
  }
}

async function renameProject(name: string): Promise<void> {
  if (!project.value) return
  try {
    project.value = await updateProject(project.value.id, { name })
    app.notify('success', '项目已重命名')
  } catch (error) {
    app.notifyError(error)
  }
}

async function toggleProjectArchive(): Promise<void> {
  if (!project.value) return
  const next = project.value.status === 'archived' ? 'active' : 'archived'
  try {
    project.value = await updateProject(project.value.id, { status: next })
    app.notify('success', next === 'archived' ? '项目已归档' : '项目已取消归档')
  } catch (error) {
    app.notifyError(error)
  }
}

async function removeProject(): Promise<void> {
  if (!project.value) return
  try {
    await deleteProject(project.value.id)
    app.notify('success', '项目已删除')
    void router.replace('/projects')
  } catch (error) {
    app.notifyError(error)
  }
}

async function exportProject(): Promise<void> {
  if (!project.value || exporting.value) return
  exporting.value = true
  try {
    const { blob, filename } = await exportProjectArchive(project.value.id)
    const url = URL.createObjectURL(blob)
    try {
      const link = document.createElement('a')
      link.href = url
      link.download = filename
      link.style.display = 'none'
      document.body.appendChild(link)
      link.click()
      document.body.removeChild(link)
    } finally {
      URL.revokeObjectURL(url)
    }
    app.notify('success', `已导出项目归档「${filename}」`)
  } catch (error) {
    app.notifyError(error)
  } finally {
    exporting.value = false
  }
}

async function renameTaskInProject(item: Task, name: string): Promise<void> {
  try {
    const updated = await updateTask(item.id, { title: name })
    tasks.value = tasks.value.map((t) => (t.id === updated.id ? updated : t))
    app.notify('success', '任务已重命名')
  } catch (error) {
    app.notifyError(error)
  }
}

async function toggleTaskArchiveInProject(item: Task): Promise<void> {
  const next = item.status === 'archived' ? 'active' : 'archived'
  try {
    const updated = await updateTask(item.id, { status: next })
    tasks.value = tasks.value.map((t) => (t.id === updated.id ? updated : t))
    app.notify('success', next === 'archived' ? '任务已归档' : '任务已取消归档')
  } catch (error) {
    app.notifyError(error)
  }
}

async function deleteTaskInProject(item: Task): Promise<void> {
  try {
    await deleteTask(item.id)
    tasks.value = tasks.value.filter((t) => t.id !== item.id)
    app.notify('success', `任务「${item.title}」已删除`)
  } catch (error) {
    app.notifyError(error)
  }
}

watch(projectId, () => void load())
onMounted(() => void load())
</script>

<template>
  <section class="dossier-page">
    <LoadingState v-if="loading" label="正在加载项目档案…" />

    <UiEmpty
      v-else-if="notFound"
      icon="folder"
      title="项目不存在"
      description="该项目可能已被删除，或链接无效。"
    >
      <template #actions>
        <RouterLink to="/projects" class="btn btn--secondary btn--sm">返回项目列表</RouterLink>
      </template>
    </UiEmpty>

    <div v-else-if="loadError" class="panel panel--error">
      <AppIcon name="alert" :size="16" />
      <div>
        <p class="panel--error__title">项目加载失败</p>
        <p class="panel--error__desc">{{ loadError }}</p>
      </div>
      <UiButton variant="ghost" size="sm" @click="load">重试</UiButton>
    </div>

    <div v-else-if="project" class="dossier">
      <!-- Left Dossier Rail -->
      <aside class="dossier-rail">
        <RouterLink to="/projects" class="dossier-back">
          <AppIcon name="arrow-left" :size="13" />
          所有项目
        </RouterLink>

        <div class="dossier-head">
          <h1 class="dossier-title">{{ project.name }}</h1>
          <EntityMenu
            :name="project.name"
            kind="project"
            :archived="project.status === 'archived'"
            @rename="renameProject"
            @toggle-archive="toggleProjectArchive"
            @remove="removeProject"
          />
        </div>

        <div class="dossier-status">
          <StatusBadge :status="project.status" kind="project" />
          <span class="dossier-date">
            创建于 <span class="num">{{ formatShortDate(project.created_at) }}</span>
          </span>
        </div>

        <p v-if="project.description" class="dossier-desc">{{ project.description }}</p>
        <p v-else class="dossier-desc dossier-desc--empty">暂无项目简介。</p>

        <div class="dossier-metrics">
          <div class="dossier-metric">
            <strong class="num">{{ tasks.length }}</strong>
            <span>任务</span>
          </div>
          <div class="dossier-metric">
            <strong class="num">{{ files.length }}</strong>
            <span>资料</span>
          </div>
          <div class="dossier-metric">
            <strong class="num">{{ seriesList.length }}</strong>
            <span>成果</span>
          </div>
        </div>

        <div class="dossier-actions">
          <UiButton variant="primary" size="sm" @click="createProjectTask">
            <AppIcon name="plus" :size="14" />
            新建任务
          </UiButton>
          <UiButton
            variant="secondary"
            size="sm"
            :disabled="addingFiles"
            @click="uploadInput?.click()"
          >
            <AppIcon name="upload" :size="14" />
            上传项目私有资料
          </UiButton>
          <UiButton
            variant="ghost"
            size="sm"
            :disabled="addingFiles"
            @click="pickerOpen = true"
          >
            <AppIcon name="library" :size="14" />
            从资料库关联
          </UiButton>
          <UiButton
            variant="ghost"
            size="sm"
            :disabled="exporting"
            @click="exportProject"
          >
            <AppIcon name="download" :size="14" />
            {{ exporting ? '正在打包导出…' : '导出项目 (.zip)' }}
          </UiButton>
          <input
            ref="uploadInput"
            type="file"
            multiple
            :accept="SUPPORTED_FILE_ACCEPT"
            class="hidden-input"
            @change="uploadLocalFiles"
          />
        </div>
      </aside>

      <!-- Right Dossier Main -->
      <div class="dossier-main">
        <UiTabs
          :model-value="activeTab"
          :items="tabItems"
          aria-label="项目档案分区"
          @update:model-value="activeTab = $event as TabKey"
        />

        <!-- Timeline -->
        <div v-if="activeTab === 'timeline'" class="dossier-panel">
          <UiEmpty
            v-if="timeline.length === 0"
            icon="clock"
            title="最近活动为空"
            description="上传资料或新建任务后，项目内的全部进展会按时间汇集在这里。"
            compact
          />
          <ol v-else class="timeline">
            <li v-for="entry in timeline" :key="entry.id" class="timeline__item">
              <span class="timeline__dot" :class="`timeline__dot--${entry.kind}`" />
              <button type="button" class="timeline__row" @click="entry.onOpen()">
                <UiBadge :tone="entry.kind === 'artifact' ? 'accent' : 'neutral'">
                  {{ entry.kind === 'task' ? '任务' : entry.kind === 'file' ? '资料' : '成果' }}
                </UiBadge>
                <span class="timeline__title">{{ entry.title }}</span>
                <span class="timeline__meta">{{ entry.meta }}</span>
                <span class="timeline__time num">{{ formatRelative(entry.time) }}</span>
              </button>
            </li>
          </ol>
        </div>

        <!-- Tasks -->
        <div v-else-if="activeTab === 'tasks'" class="dossier-panel">
          <UiEmpty
            v-if="tasks.length === 0"
            icon="flag"
            title="项目内还没有任务"
            description="新建任务后，它会自动继承当前项目的全部资料。"
            compact
          >
            <template #actions>
              <UiButton variant="primary" size="sm" @click="createProjectTask">
                <AppIcon name="plus" :size="14" />
                新建任务
              </UiButton>
            </template>
          </UiEmpty>
          <UiTable
            v-else
            :columns="taskColumns"
            :rows="tasks"
            clickable
            @row-click="router.push({ name: 'task', params: { id: $event.id } })"
          >
            <template #cell-title="{ row }">
              <span class="row-title">{{ row.title }}</span>
            </template>
            <template #cell-status="{ row }">
              <StatusBadge :status="row.status" kind="task" />
            </template>
            <template #cell-updated_at="{ row }">
              <span class="row-muted">{{ formatRelative(row.last_message_at || row.updated_at) }}</span>
            </template>
            <template #cell-actions="{ row }">
              <div @click.stop>
                <EntityMenu
                  :name="row.title"
                  kind="task"
                  :archived="row.status === 'archived'"
                  @rename="renameTaskInProject(row, $event)"
                  @toggle-archive="toggleTaskArchiveInProject(row)"
                  @remove="deleteTaskInProject(row)"
                />
              </div>
            </template>
          </UiTable>
        </div>

        <!-- Files -->
        <div v-else-if="activeTab === 'files'" class="dossier-panel">
          <UiEmpty
            v-if="files.length === 0"
            icon="file"
            title="项目还没有关联资料"
            description="上传项目私有资料，或从全局资料库中关联。"
            compact
          />
          <UiTable
            v-else
            :columns="fileColumns"
            :rows="files"
            :row-key="(row) => row.file.id"
            clickable
            @row-click="(row) => { previewTab = 'content'; previewFile = row.file }"
          >
            <template #cell-filename="{ row }">
              <div class="file-cell">
                <AppIcon name="file" :size="14" class="file-cell__icon" />
                <span class="row-title">{{ row.file.filename }}</span>
                <UiBadge mono>{{ fileTypeLabel(row.file.file_type) }}</UiBadge>
              </div>
            </template>
            <template #cell-scope="{ row }">
              <UiBadge :tone="row.file.owner_project_id ? 'accent' : 'neutral'">
                {{ row.file.owner_project_id ? '项目私有' : '资料库引用' }}
              </UiBadge>
            </template>
            <template #cell-size="{ row }">
              <span class="row-muted">{{ formatBytes(row.file.size) }}</span>
            </template>
            <template #cell-actions="{ row }">
              <div class="row-actions" @click.stop>
                <UiButton variant="ghost" size="sm" @click="openChunks(row.file)">切片</UiButton>
                <UiButton variant="ghost" size="sm" @click="removeTarget = row">移除</UiButton>
              </div>
            </template>
          </UiTable>
        </div>

        <!-- Artifacts -->
        <div v-else class="dossier-panel">
          <UiEmpty
            v-if="seriesList.length === 0"
            icon="layers"
            title="还没有项目成果"
            description="在任务工作台生成并保存成果后，会自动汇集在这里。"
            compact
          />
          <UiTable
            v-else
            :columns="artifactColumns"
            :rows="seriesList"
            clickable
            @row-click="
              router.push({
                name: 'task',
                params: { id: $event.task_id },
                query: { tab: 'artifacts' },
              })
            "
          >
            <template #cell-title="{ row }">
              <span class="row-title">{{ row.title }}</span>
            </template>
            <template #cell-task="{ row }">
              <span class="row-muted">{{ taskTitle(row.task_id) }}</span>
            </template>
            <template #cell-updated_at="{ row }">
              <span class="row-muted">{{ formatRelative(row.updated_at) }}</span>
            </template>
          </UiTable>
        </div>
      </div>

      <FilePreviewModal
        :file-id="previewFile?.id ?? null"
        :initial-tab="previewTab"
        @close="previewFile = null"
      />

      <FilePickerModal
        :open="pickerOpen"
        :exclude-ids="excludedFileIds"
        title="从资料库关联文件"
        description="关联后的文件会成为本项目下所有任务的默认继承上下文。"
        confirm-label="关联到项目"
        @close="pickerOpen = false"
        @selected="addFiles"
      />

      <ConfirmDialog
        :open="Boolean(removeTarget)"
        title="移除项目文件"
        :message="removeFileMessage"
        confirm-label="移除"
        danger
        :busy="removeBusy"
        @close="removeTarget = null"
        @confirm="confirmRemoveFile"
      />
    </div>
  </section>
</template>

<style scoped>
.dossier-page {
  min-height: 60vh;
}

.dossier {
  display: grid;
  grid-template-columns: 276px minmax(0, 1fr);
  gap: var(--space-8);
  align-items: start;
}

.dossier-rail {
  position: sticky;
  top: calc(var(--topbar-height) + var(--space-6));
  padding: 20px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-lg);
  background: var(--bg-paper);
  box-shadow: var(--shadow-xs), var(--surface-edge);
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.dossier-back {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.dossier-back:hover {
  color: var(--text);
}

.dossier-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
}

.dossier-title {
  margin: 0;
  font-size: var(--text-lg);
  line-height: 1.3;
  word-break: break-word;
}

.dossier-status {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 10px;
}

.dossier-date {
  font-size: var(--text-xs);
  color: var(--text-faint);
  white-space: nowrap;
}

.dossier-desc {
  margin: 0;
  font-size: var(--text-sm);
  line-height: 1.65;
  color: var(--text-secondary);
}

.dossier-desc--empty {
  color: var(--text-faint);
}

.dossier-metrics {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  border-top: 1px solid var(--rule);
  border-bottom: 1px solid var(--rule);
  padding: 12px 0;
}

.dossier-metric {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.dossier-metric strong {
  font-size: var(--text-lg);
  font-weight: 600;
  color: var(--text);
}

.dossier-metric span {
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.dossier-actions {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.dossier-actions :deep(.btn) {
  justify-content: flex-start;
}

.hidden-input {
  display: none;
}

.dossier-main {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
}

.dossier-panel {
  min-width: 0;
}

.timeline {
  list-style: none;
  margin: 0;
  padding: 0;
  border-left: 1px solid var(--rule);
  margin-left: 6px;
}

.timeline__item {
  position: relative;
  padding-left: 18px;
}

.timeline__dot {
  position: absolute;
  left: -4px;
  top: 16px;
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--text-faint);
}

.timeline__dot--artifact {
  background: var(--accent);
}

.timeline__dot--task {
  background: var(--text-secondary);
}

.timeline__row {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  padding: 10px 10px;
  border: 0;
  border-bottom: 1px solid var(--rule);
  background: transparent;
  text-align: left;
  cursor: pointer;
}

.timeline__row:hover {
  background: var(--bg-hover);
}

.timeline__title {
  flex: 1;
  min-width: 0;
  font-size: var(--text-sm);
  font-weight: 500;
  color: var(--text);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.timeline__meta {
  font-size: var(--text-xs);
  color: var(--text-muted);
  white-space: nowrap;
}

.timeline__time {
  font-size: var(--text-xs);
  color: var(--text-faint);
  white-space: nowrap;
}

.file-cell {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.file-cell__icon {
  color: var(--text-faint);
  flex-shrink: 0;
}

.row-title {
  font-size: var(--text-sm);
  font-weight: 500;
  color: var(--text);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.row-muted {
  color: var(--text-muted);
}

.row-actions {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}
</style>
