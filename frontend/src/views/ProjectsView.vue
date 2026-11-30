<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import AppIcon from '@/components/AppIcon.vue'
import EmptyState from '@/components/EmptyState.vue'
import EntityMenu from '@/components/EntityMenu.vue'
import LoadingState from '@/components/LoadingState.vue'
import NewProjectModal from '@/components/NewProjectModal.vue'
import PageHeader from '@/components/PageHeader.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import { deleteProject, listProjects, updateProject } from '@/api/endpoints'
import type { Project } from '@/api/types'
import { useAppStore } from '@/stores/app'
import { errorMessage } from '@/utils/errors'
import { formatRelative } from '@/utils/format'

const app = useAppStore()

const projects = ref<Project[]>([])
const loading = ref(true)
const loadError = ref<string | null>(null)
const search = ref('')
const statusFilter = ref<string>('all')
const newProjectOpen = ref(false)

const filteredProjects = computed(() => {
  const keyword = search.value.trim().toLowerCase()
  return projects.value.filter((project) => {
    const matchesStatus = statusFilter.value === 'all' || project.status === statusFilter.value
    const matchesKeyword =
      keyword.length === 0 ||
      project.name.toLowerCase().includes(keyword) ||
      (project.description ?? '').toLowerCase().includes(keyword)
    return matchesStatus && matchesKeyword
  })
})

const hasFilters = computed(() => search.value.trim().length > 0 || statusFilter.value !== 'all')

async function load(): Promise<void> {
  loading.value = true
  loadError.value = null
  try {
    projects.value = await listProjects({ limit: 200 })
  } catch (error) {
    loadError.value = errorMessage(error)
    projects.value = []
  } finally {
    loading.value = false
  }
}

function onCreated(project: Project): void {
  newProjectOpen.value = false
  projects.value = [project, ...projects.value]
}

async function renameProject(project: Project, name: string): Promise<void> {
  try {
    await updateProject(project.id, { name })
    app.notify('success', '项目已重命名')
    await load()
  } catch (error) {
    app.notifyError(error)
  }
}

async function toggleProjectArchive(project: Project): Promise<void> {
  try {
    const next = project.status === 'archived' ? 'active' : 'archived'
    await updateProject(project.id, { status: next })
    app.notify('success', next === 'archived' ? '项目已归档' : '项目已取消归档')
    await load()
  } catch (error) {
    app.notifyError(error)
  }
}

async function removeProject(project: Project): Promise<void> {
  try {
    await deleteProject(project.id)
    app.notify('success', '项目「' + project.name + '」已删除')
    await load()
  } catch (error) {
    app.notifyError(error)
  }
}

onMounted(() => {
  void load()
  void app.loadWorkspace()
})
</script>

<template>
  <div class="projects-page">
    <PageHeader title="Projects" description="长期项目及其资料、任务的组织单元。">
      <template #actions>
        <button type="button" class="btn btn--ghost btn--icon" title="刷新" @click="load">
          <AppIcon name="refresh" :size="16" />
        </button>
        <button type="button" class="btn btn--primary" @click="newProjectOpen = true">
          <AppIcon name="plus" :size="16" />
          新建 Project
        </button>
      </template>
    </PageHeader>

    <div class="toolbar">
      <div class="search-box">
        <AppIcon name="search" :size="15" />
        <input
          v-model="search"
          type="search"
          class="search-box__input"
          placeholder="搜索项目名称或描述…"
          aria-label="搜索项目"
        />
      </div>
      <select v-model="statusFilter" class="select select--compact" aria-label="按状态筛选">
        <option value="all">全部状态</option>
        <option value="active">进行中</option>
        <option value="archived">已归档</option>
      </select>
      <span class="toolbar__count">{{ filteredProjects.length }} / {{ projects.length }} 个项目</span>
    </div>

    <LoadingState v-if="loading" label="正在加载项目…" />

    <div v-else-if="loadError" class="panel panel--error">
      <AppIcon name="alert" :size="16" />
      <div>
        <p class="panel--error__title">项目加载失败</p>
        <p class="panel--error__desc">{{ loadError }}</p>
      </div>
      <button type="button" class="btn btn--ghost btn--sm" @click="load">重试</button>
    </div>

    <EmptyState
      v-else-if="projects.length === 0"
      icon="folder"
      title="还没有 Project"
      description="创建一个 Project，把长期跟进的工作和资料沉淀下来。"
    >
      <button type="button" class="btn btn--primary" @click="newProjectOpen = true">
        <AppIcon name="plus" :size="16" />
        新建 Project
      </button>
    </EmptyState>

    <EmptyState
      v-else-if="filteredProjects.length === 0"
      icon="search"
      title="没有匹配的项目"
      description="尝试调整搜索关键词或状态筛选。"
    />

    <ul v-else class="project-list">
      <li v-for="project in filteredProjects" :key="project.id" class="project-row-item">
        <RouterLink :to="`/projects/${project.id}`" class="project-row" data-glow>
          <span class="project-row__icon"><AppIcon name="folder" :size="16" /></span>
          <span class="project-row__main">
            <span class="project-card__name">{{ project.name }}</span>
            <span class="project-row__desc">{{ project.description || '暂无描述' }}</span>
          </span>
          <span class="project-row__stats">
            {{ project.task_count }} {{ project.task_count === 1 ? 'Task' : 'Tasks' }} ·
            {{ project.file_count }} 个文件
          </span>
          <span class="project-row__updated">更新于 {{ formatRelative(project.updated_at) }}</span>
          <StatusBadge :status="project.status" kind="project" />
          <AppIcon name="chevron-right" :size="14" class="project-row__chevron" />
        </RouterLink>
        <EntityMenu
          kind="project"
          :name="project.name"
          :archived="project.status === 'archived'"
          @rename="(name) => renameProject(project, name)"
          @toggle-archive="toggleProjectArchive(project)"
          @remove="removeProject(project)"
        />
      </li>
    </ul>

    <NewProjectModal :open="newProjectOpen" @close="newProjectOpen = false" @created="onCreated" />
  </div>
</template>
<style scoped>
.projects-page {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

/* PageHeader is shared and already carries its own rhythm; the flex gap owns
   the space below it so the toolbar does not drift away from the title. */
.projects-page .page-header {
  margin-bottom: 0;
}

/* -------------------------------- toolbar -------------------------------- */

.toolbar {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 7px 10px 7px 7px;
  border: 1px solid rgba(255, 255, 255, 0.06);
  border-radius: 13px;
  background: linear-gradient(160deg, rgba(255, 255, 255, 0.035), rgba(255, 255, 255, 0.008));
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.04);
}

.search-box {
  display: flex;
  align-items: center;
  gap: 8px;
  width: min(380px, 100%);
  height: 34px;
  padding: 0 11px;
  border: 1px solid var(--glass-border);
  border-radius: 9px;
  background: rgba(0, 0, 0, 0.3);
  color: var(--text-faint);
  transition:
    border-color var(--dur-2) var(--ease-soft),
    background var(--dur-2) var(--ease-soft),
    box-shadow var(--dur-2) var(--ease-soft);
}

.search-box svg {
  flex-shrink: 0;
  color: var(--text-faint);
  transition: color var(--dur-2) var(--ease-soft);
}

.search-box:hover {
  border-color: var(--border-strong);
}

.search-box:focus-within {
  border-color: var(--accent-border);
  background: rgba(122, 162, 255, 0.06);
  box-shadow:
    0 0 0 3px rgba(79, 124, 255, 0.16),
    0 0 22px -6px rgba(34, 211, 238, 0.5);
}

.search-box:focus-within svg {
  color: var(--accent-hover);
}

.search-box__input {
  flex: 1;
  min-width: 0;
  height: 100%;
  border: none;
  background: transparent;
  color: var(--text);
  font-family: var(--font-mono);
  font-size: 11.5px;
  letter-spacing: 0.02em;
  outline: none;
}

.search-box__input::placeholder {
  color: var(--text-faint);
}

/* the global .select stays the base; nudge it to match the tool strip */
.toolbar .select {
  flex-shrink: 0;
  width: auto;
  min-width: 132px;
  height: 34px;
  border-color: var(--glass-border);
  border-radius: 9px;
  background-color: rgba(0, 0, 0, 0.3);
  font-family: var(--font-mono);
  font-size: 11.5px;
  letter-spacing: 0.04em;
  color: var(--text-secondary);
}

.toolbar__count {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  margin-left: auto;
  padding-right: 3px;
  font-family: var(--font-mono);
  font-size: 9.5px;
  letter-spacing: 0.12em;
  text-transform: uppercase;
  color: var(--text-faint);
  white-space: nowrap;
}

.toolbar__count::before {
  content: '';
  width: 5px;
  height: 5px;
  flex-shrink: 0;
  border-radius: 50%;
  background: var(--aqua);
  box-shadow: 0 0 10px 1px rgba(34, 211, 238, 0.5);
}

/* empty states read as part of the ledger surface, not loose text */
.projects-page > .empty-state {
  border: 1px solid rgba(255, 255, 255, 0.075);
  border-radius: var(--radius-lg);
  background: var(--glass-solid);
  box-shadow: var(--glass-depth);
}

/* ------------------------------ ledger card ------------------------------ */

.project-list {
  list-style: none;
  margin: 0;
  padding: 6px;
  border: 1px solid rgba(255, 255, 255, 0.075);
  border-radius: var(--radius-lg);
  background: var(--glass-solid);
  box-shadow: var(--glass-depth);
}

.project-row-item {
  position: relative;
  display: flex;
  align-items: center;
  gap: 2px;
  border: 1px solid transparent;
  border-radius: 10px;
  transition:
    background var(--dur-2) var(--ease-soft),
    border-color var(--dur-2) var(--ease-soft);
}

/* hairline between ledger rows, inset so it never touches the row radius */
.project-row-item + .project-row-item::before {
  content: '';
  position: absolute;
  top: -1px;
  left: 12px;
  right: 12px;
  height: 1px;
  background: rgba(255, 255, 255, 0.055);
  pointer-events: none;
  transition: opacity var(--dur-2) var(--ease-soft);
}

.project-row-item:hover {
  background: rgba(255, 255, 255, 0.035);
  border-color: rgba(255, 255, 255, 0.07);
}

.project-row-item:hover::before,
.project-row-item:hover + .project-row-item::before {
  opacity: 0;
}

.project-row {
  display: grid;
  grid-template-columns: 30px minmax(0, 1fr) 148px 122px 82px 14px;
  align-items: center;
  gap: 14px;
  flex: 1;
  min-width: 0;
  min-height: 58px;
  padding: 10px 8px 10px 10px;
  border-radius: 10px;
  color: inherit;
}

.project-row__icon {
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  border: 1px solid rgba(122, 162, 255, 0.18);
  border-radius: 9px;
  background: linear-gradient(150deg, rgba(79, 124, 255, 0.2), rgba(34, 211, 238, 0.06));
  color: var(--accent-hover);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.12);
  transition:
    border-color var(--dur-2) var(--ease-soft),
    box-shadow var(--dur-2) var(--ease-soft),
    color var(--dur-2) var(--ease-soft);
}

.project-row:hover .project-row__icon {
  border-color: rgba(122, 162, 255, 0.38);
  color: var(--aqua);
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.16),
    0 0 18px -6px rgba(79, 124, 255, 0.9);
}

.project-row__main {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.project-card__name {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 14px;
  font-weight: 560;
  letter-spacing: -0.015em;
  line-height: 1.35;
  color: var(--text);
}

.project-row__desc {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 11.5px;
  letter-spacing: 0.005em;
  line-height: 1.4;
  color: var(--text-muted);
}

.project-row__stats {
  overflow: hidden;
  text-overflow: ellipsis;
  font-family: var(--font-mono);
  font-size: 9.5px;
  letter-spacing: 0.1em;
  text-transform: uppercase;
  color: var(--text-faint);
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.project-row__updated {
  font-family: var(--font-mono);
  font-size: 9.5px;
  letter-spacing: 0.06em;
  color: var(--text-faint);
  white-space: nowrap;
}

/* StatusBadge renders its own root here: only the column alignment is ours */
.project-row > .status-badge {
  justify-self: end;
}

.project-row__chevron {
  justify-self: end;
  color: var(--text-faint);
  opacity: 0.55;
  transition:
    color var(--dur-2) var(--ease-soft),
    opacity var(--dur-2) var(--ease-soft),
    transform var(--dur-2) var(--ease-soft);
}

.project-row:hover .project-row__chevron {
  color: var(--accent-hover);
  opacity: 1;
  transform: translateX(2px);
}

.project-row:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: -2px;
  border-radius: 10px;
}

/* ------------------------------- responsive ------------------------------ */

@media (max-width: 1080px) {
  .project-row {
    grid-template-columns: 30px minmax(0, 1fr) 132px auto 78px 14px;
  }
}

@media (max-width: 900px) {
  .project-row {
    grid-template-columns: 30px minmax(0, 1fr) auto 14px;
  }

  .project-row__stats,
  .project-row__updated {
    display: none;
  }
}

@media (max-width: 760px) {
  .toolbar {
    flex-wrap: wrap;
  }

  .toolbar__count {
    margin-left: 0;
  }
}
</style>
