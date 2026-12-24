<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import AppIcon from '@/components/AppIcon.vue'
import EntityMenu from '@/components/EntityMenu.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiEmpty from '@/components/ui/UiEmpty.vue'
import UiSelect, { type UiSelectOption } from '@/components/ui/UiSelect.vue'
import UiSkeleton from '@/components/ui/UiSkeleton.vue'
import UiTable, { type UiTableColumn } from '@/components/ui/UiTable.vue'
import UiTooltip from '@/components/ui/UiTooltip.vue'
import {
  createTask,
  deleteTask,
  listProjects,
  listTasks,
  updateTask,
} from '@/api/endpoints'
import type { Project, Task, TaskStatus } from '@/api/types'
import { useAppStore } from '@/stores/app'
import { errorMessage } from '@/utils/errors'
import { formatRelative } from '@/utils/format'
import { sortRows, type SortDirection } from '@/utils/ui'

const router = useRouter()
const app = useAppStore()

const tasks = ref<Task[]>([])
const projects = ref<Project[]>([])
const loading = ref(true)
const error = ref<string | null>(null)
const creating = ref(false)

const search = ref('')
const statusFilter = ref<'all' | 'active' | 'completed' | 'archived'>('all')
const projectFilter = ref<string>('all')
const sortKey = ref<string>('updated_at')
const sortDir = ref<SortDirection>('desc')

const projectNames = computed(() => {
  const map = new Map<string, string>()
  for (const project of projects.value) map.set(project.id, project.name)
  return map
})

const projectFilterOptions = computed<UiSelectOption[]>(() => [
  { value: 'all', label: '全部范围' },
  { value: 'global', label: '仅全局任务' },
  ...projects.value.map((project) => ({ value: project.id, label: project.name })),
])

const statusFilterOptions: UiSelectOption[] = [
  { value: 'all', label: '全部状态' },
  { value: 'active', label: '进行中' },
  { value: 'completed', label: '已完成' },
  { value: 'archived', label: '已归档' },
]

const columns: UiTableColumn[] = [
  { key: 'title', label: '任务', sortable: true },
  { key: 'project', label: '所属项目', width: '180px', sortable: true },
  { key: 'status', label: '状态', width: '96px', sortable: true },
  { key: 'model', label: '模型', width: '210px' },
  { key: 'updated_at', label: '最近活动', width: '120px', align: 'right', sortable: true, mono: true },
  { key: 'actions', label: '', width: '48px', align: 'right' },
]

function projectLabel(task: Task): string {
  if (!task.project_id) return '全局任务'
  return projectNames.value.get(task.project_id) ?? '关联项目'
}

function modelLabel(task: Task): string {
  if (!task.model_provider || !task.model_name) {
    const def = app.defaultModel
    return def?.model ? `默认 · ${def.model}` : '跟随默认'
  }
  return `${task.model_provider} / ${task.model_name}`
}

const hasFilters = computed(
  () =>
    search.value.trim().length > 0 ||
    statusFilter.value !== 'all' ||
    projectFilter.value !== 'all',
)

function clearFilters(): void {
  search.value = ''
  statusFilter.value = 'all'
  projectFilter.value = 'all'
}

const visibleTasks = computed(() => {
  const keyword = search.value.trim().toLowerCase()
  const list = tasks.value.filter((task) => {
    if (statusFilter.value !== 'all' && task.status !== statusFilter.value) return false
    if (projectFilter.value === 'global' && task.project_id) return false
    if (
      projectFilter.value !== 'all' &&
      projectFilter.value !== 'global' &&
      task.project_id !== projectFilter.value
    ) {
      return false
    }
    if (!keyword) return true
    return (
      task.title.toLowerCase().includes(keyword) ||
      (task.description ?? '').toLowerCase().includes(keyword) ||
      projectLabel(task).toLowerCase().includes(keyword)
    )
  })
  return sortRows(list, sortKey.value, sortDir.value, (row, key) => {
    if (key === 'project') return projectLabel(row)
    if (key === 'updated_at') return row.last_message_at || row.updated_at
    return (row as unknown as Record<string, unknown>)[key]
  })
})

function onSort(payload: { key: string; dir: SortDirection }): void {
  sortKey.value = payload.key
  sortDir.value = payload.dir
}

async function load(): Promise<void> {
  loading.value = true
  error.value = null
  try {
    const [taskResult, projectResult] = await Promise.all([
      listTasks({ limit: 200 }),
      listProjects({ limit: 200 }),
    ])
    tasks.value = taskResult
    projects.value = projectResult
  } catch (err) {
    error.value = errorMessage(err)
    tasks.value = []
  } finally {
    loading.value = false
  }
}

async function createNewTask(): Promise<void> {
  if (creating.value) return
  creating.value = true
  try {
    const task = await createTask({ title: '未命名任务' })
    app.notify('success', '任务已创建')
    void router.push({ name: 'task', params: { id: task.id } })
  } catch (err) {
    app.notifyError(err)
  } finally {
    creating.value = false
  }
}

async function renameTask(task: Task, title: string): Promise<void> {
  try {
    await updateTask(task.id, { title })
    app.notify('success', '任务已重命名')
    await load()
  } catch (err) {
    app.notifyError(err)
  }
}

async function toggleArchive(task: Task): Promise<void> {
  try {
    const next: TaskStatus = task.status === 'archived' ? 'active' : 'archived'
    await updateTask(task.id, { status: next })
    app.notify('success', next === 'archived' ? '任务已归档' : '任务已取消归档')
    await load()
  } catch (err) {
    app.notifyError(err)
  }
}

async function removeTask(task: Task): Promise<void> {
  try {
    await deleteTask(task.id)
    app.notify('success', `任务「${task.title}」已删除`)
    await load()
  } catch (err) {
    app.notifyError(err)
  }
}

onMounted(() => {
  void load()
})
</script>

<template>
  <section class="index-page">
    <header class="index-head">
      <div>
        <h1 class="index-head__title font-display">全部任务</h1>
        <p class="index-head__desc">全局与项目内的全部任务索引，按状态、项目与最近活动快速检索。</p>
      </div>
      <div class="index-head__actions">
        <UiTooltip content="刷新">
          <UiButton variant="ghost" size="sm" icon-only aria-label="刷新" @click="load">
            <AppIcon name="refresh" :size="15" />
          </UiButton>
        </UiTooltip>
        <UiButton variant="primary" size="sm" :loading="creating" @click="createNewTask">
          <AppIcon v-if="!creating" name="plus" :size="14" />
          新建任务
        </UiButton>
      </div>
    </header>

    <div class="index-bar">
      <div class="index-search">
        <AppIcon name="search" :size="14" class="index-search__icon" />
        <input
          v-model="search"
          type="search"
          class="index-search__input"
          placeholder="搜索任务标题、描述或项目…"
          aria-label="搜索任务"
        />
      </div>

      <UiSelect
        v-model="projectFilter"
        :options="projectFilterOptions"
        compact
        aria-label="按项目筛选"
      />

      <UiSelect
        :model-value="statusFilter"
        :options="statusFilterOptions"
        compact
        aria-label="按状态筛选"
        @update:model-value="statusFilter = $event as 'all' | 'active' | 'completed' | 'archived'"
      />

      <UiButton v-if="hasFilters" variant="ghost" size="sm" @click="clearFilters">
        清空筛选
      </UiButton>

      <span class="index-bar__count num">{{ visibleTasks.length }} / {{ tasks.length }}</span>
    </div>

    <UiSkeleton v-if="loading" variant="list" :rows="6" />

    <div v-else-if="error" class="panel panel--error">
      <AppIcon name="alert" :size="16" />
      <div>
        <p class="panel--error__title">任务加载失败</p>
        <p class="panel--error__desc">{{ error }}</p>
      </div>
      <UiButton variant="ghost" size="sm" @click="load">重试</UiButton>
    </div>

    <UiEmpty
      v-else-if="tasks.length === 0"
      icon="flag"
      title="还没有任务"
      description="创建一个任务，进入三栏工作台开始整理资料、对话与沉淀成果。"
    >
      <template #actions>
        <UiButton variant="primary" size="sm" :loading="creating" @click="createNewTask">
          <AppIcon v-if="!creating" name="plus" :size="14" />
          新建任务
        </UiButton>
      </template>
    </UiEmpty>

    <UiTable
      v-else
      :columns="columns"
      :rows="visibleTasks"
      :sort-key="sortKey"
      :sort-dir="sortDir"
      clickable
      empty-text="没有匹配的任务"
      @sort="onSort"
      @row-click="router.push(`/tasks/${$event.id}`)"
    >
      <template #cell-title="{ row }">
        <div class="cell-primary">
          <AppIcon name="flag" :size="14" class="cell-primary__icon" />
          <div class="cell-primary__text">
            <span class="cell-primary__title">{{ row.title }}</span>
            <span v-if="row.description" class="cell-primary__sub">{{ row.description }}</span>
          </div>
        </div>
      </template>

      <template #cell-project="{ row }">
        <UiBadge :tone="row.project_id ? 'neutral' : 'accent'">
          {{ projectLabel(row) }}
        </UiBadge>
      </template>

      <template #cell-status="{ row }">
        <StatusBadge :status="row.status" kind="task" />
      </template>

      <template #cell-model="{ row }">
        <span class="cell-mono num" :title="modelLabel(row)">{{ modelLabel(row) }}</span>
      </template>

      <template #cell-updated_at="{ row }">
        <span class="cell-muted">{{ formatRelative(row.last_message_at || row.updated_at) }}</span>
      </template>

      <template #cell-actions="{ row }">
        <div @click.stop>
          <EntityMenu
            :name="row.title"
            kind="task"
            :archived="row.status === 'archived'"
            @rename="renameTask(row, $event)"
            @toggle-archive="toggleArchive(row)"
            @remove="removeTask(row)"
          />
        </div>
      </template>
    </UiTable>
  </section>
</template>

<style scoped>
.index-page {
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
}

.index-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: var(--space-4);
  padding-bottom: var(--space-5);
  border-bottom: 1px solid var(--rule);
}

.index-head__title {
  margin: 0;
  font-size: 34px;
  line-height: 1.1;
}

.index-head__desc {
  margin: 6px 0 0;
  font-size: var(--text-sm);
  color: var(--text-muted);
}

.index-head__actions {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

.index-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-3);
}

.index-search {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 1 1 260px;
  max-width: 360px;
  height: 36px;
  padding: 0 12px;
  border: 1px solid var(--rule-strong);
  border-radius: var(--radius-sm);
  background: var(--bg-paper);
  box-shadow: var(--shadow-xs);
}

.index-search:focus-within {
  border-color: var(--accent);
  box-shadow: 0 0 0 3px var(--accent-soft);
}

.index-search__icon {
  color: var(--text-muted);
  flex-shrink: 0;
}

.index-search__input {
  flex: 1;
  min-width: 0;
  border: 0;
  background: transparent;
  color: var(--text);
  font-size: var(--text-sm);
  outline: none;
}

.index-search__input::placeholder {
  color: var(--text-faint);
}

.index-bar__count {
  margin-left: auto;
  font-size: var(--text-xs);
  color: var(--text-faint);
}

.cell-primary {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.cell-primary__icon {
  color: var(--text-faint);
  flex-shrink: 0;
}

.cell-primary__text {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.cell-primary__title {
  font-size: var(--text-base);
  font-weight: 500;
  color: var(--text);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.cell-primary__sub {
  font-size: var(--text-xs);
  color: var(--text-muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.cell-mono {
  display: inline-block;
  max-width: 194px;
  font-size: var(--text-xs);
  color: var(--text-muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  vertical-align: middle;
}

.cell-muted {
  color: var(--text-muted);
}
</style>
