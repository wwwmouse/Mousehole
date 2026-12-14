<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import AppIcon from '@/components/AppIcon.vue'
import EntityMenu from '@/components/EntityMenu.vue'
import LoadingState from '@/components/LoadingState.vue'
import NewProjectModal from '@/components/NewProjectModal.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiEmpty from '@/components/ui/UiEmpty.vue'
import UiTable, { type UiTableColumn } from '@/components/ui/UiTable.vue'
import { deleteProject, listProjects, updateProject } from '@/api/endpoints'
import type { Project } from '@/api/types'
import { useAppStore } from '@/stores/app'
import { errorMessage } from '@/utils/errors'
import { formatRelative } from '@/utils/format'
import { sortRows, type SortDirection } from '@/utils/ui'

const router = useRouter()
const app = useAppStore()

const projects = ref<Project[]>([])
const loading = ref(true)
const loadError = ref<string | null>(null)
const search = ref('')
const statusFilter = ref<'all' | 'active' | 'archived'>('all')
const viewMode = ref<'grid' | 'table'>('grid')
const sortKey = ref<string>('updated_at')
const sortDir = ref<SortDirection>('desc')
const newProjectOpen = ref(false)

const columns: UiTableColumn[] = [
  { key: 'name', label: '项目', sortable: true },
  { key: 'status', label: '状态', width: '104px', sortable: true },
  { key: 'task_count', label: '任务', width: '84px', align: 'right', sortable: true, mono: true },
  { key: 'file_count', label: '资料', width: '84px', align: 'right', sortable: true, mono: true },
  { key: 'updated_at', label: '最近更新', width: '128px', align: 'right', sortable: true, mono: true },
  { key: 'actions', label: '', width: '48px', align: 'right' },
]

const filteredProjects = computed(() => {
  const keyword = search.value.trim().toLowerCase()
  const list = projects.value.filter((project) => {
    const matchesStatus = statusFilter.value === 'all' || project.status === statusFilter.value
    const matchesKeyword =
      keyword.length === 0 ||
      project.name.toLowerCase().includes(keyword) ||
      (project.description ?? '').toLowerCase().includes(keyword)
    return matchesStatus && matchesKeyword
  })
  return sortRows(list, sortKey.value, sortDir.value)
})

function onSort(payload: { key: string; dir: SortDirection }): void {
  sortKey.value = payload.key
  sortDir.value = payload.dir
}

function trackSpotlight(event: PointerEvent): void {
  const el = event.currentTarget as HTMLElement | null
  if (!el) return
  const rect = el.getBoundingClientRect()
  el.style.setProperty('--mx', `${event.clientX - rect.left}px`)
  el.style.setProperty('--my', `${event.clientY - rect.top}px`)
}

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
    app.notify('success', `项目「${project.name}」已删除`)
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
  <section class="index-page">
    <header class="index-head">
      <div>
        <span class="index-head__eyebrow">PROJECT DOSSIERS</span>
        <h1 class="index-head__title font-display">项目档案</h1>
        <p class="index-head__desc">长期研究主题的容器：自动共享资料上下文，沉淀所有任务与版本成果。</p>
      </div>
      <div class="index-head__actions">
        <UiButton variant="ghost" size="sm" icon-only title="刷新" @click="load">
          <AppIcon name="refresh" :size="15" />
        </UiButton>
        <UiButton variant="primary" size="sm" @click="newProjectOpen = true">
          <AppIcon name="plus" :size="14" />
          新建项目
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
          placeholder="搜索项目名称或描述…"
          aria-label="搜索项目"
        />
      </div>

      <div class="index-seg" role="group" aria-label="按状态筛选">
        <button
          type="button"
          class="index-seg__btn"
          :class="{ 'index-seg__btn--active': statusFilter === 'all' }"
          @click="statusFilter = 'all'"
        >
          全部
        </button>
        <button
          type="button"
          class="index-seg__btn"
          :class="{ 'index-seg__btn--active': statusFilter === 'active' }"
          @click="statusFilter = 'active'"
        >
          进行中
        </button>
        <button
          type="button"
          class="index-seg__btn"
          :class="{ 'index-seg__btn--active': statusFilter === 'archived' }"
          @click="statusFilter = 'archived'"
        >
          已归档
        </button>
      </div>

      <span class="index-bar__count num">
        {{ filteredProjects.length }} / {{ projects.length }}
      </span>

      <div class="index-seg" role="group" aria-label="切换视图">
        <button
          type="button"
          class="index-seg__btn"
          :class="{ 'index-seg__btn--active': viewMode === 'grid' }"
          title="档案卡片视图"
          @click="viewMode = 'grid'"
        >
          <AppIcon name="grid" :size="13" />
        </button>
        <button
          type="button"
          class="index-seg__btn"
          :class="{ 'index-seg__btn--active': viewMode === 'table' }"
          title="紧凑表格视图"
          @click="viewMode = 'table'"
        >
          <AppIcon name="list" :size="13" />
        </button>
      </div>
    </div>

    <LoadingState v-if="loading" label="正在加载项目…" />

    <div v-else-if="loadError" class="panel panel--error">
      <AppIcon name="alert" :size="16" />
      <div>
        <p class="panel--error__title">项目加载失败</p>
        <p class="panel--error__desc">{{ loadError }}</p>
      </div>
      <UiButton variant="ghost" size="sm" @click="load">重试</UiButton>
    </div>

    <UiEmpty
      v-else-if="projects.length === 0"
      icon="folder"
      title="还没有项目"
      description="创建一个项目，把长期跟进的资料、任务和成果归档在一起。"
    >
      <template #actions>
        <UiButton variant="primary" size="sm" @click="newProjectOpen = true">
          <AppIcon name="plus" :size="14" />
          新建项目
        </UiButton>
      </template>
    </UiEmpty>

    <!-- Editorial Dossier Card Gallery -->
    <div v-else-if="viewMode === 'grid'" v-stagger class="dossier-grid">
      <article
        v-for="project in filteredProjects"
        :key="project.id"
        class="dossier-card spotlight-surface"
        @pointermove="trackSpotlight"
        @click="router.push(`/projects/${project.id}`)"
      >
        <div class="dossier-card__top">
          <span class="dossier-card__icon">
            <AppIcon name="folder" :size="16" />
          </span>
          <StatusBadge :status="project.status" kind="project" />
          <div class="dossier-card__menu" @click.stop>
            <EntityMenu
              :name="project.name"
              kind="project"
              :archived="project.status === 'archived'"
              @rename="renameProject(project, $event)"
              @toggle-archive="toggleProjectArchive(project)"
              @remove="removeProject(project)"
            />
          </div>
        </div>

        <h2 class="project-card__name dossier-card__title">{{ project.name }}</h2>
        <p class="dossier-card__desc">
          {{ project.description || '长期研究档案 · 资料自动对项目内全部任务生效。' }}
        </p>

        <footer class="dossier-card__foot num">
          <span class="dossier-card__stat">
            <AppIcon name="flag" :size="12" />
            {{ project.task_count }} 任务
          </span>
          <span class="dossier-card__stat">
            <AppIcon name="file" :size="12" />
            {{ project.file_count }} 资料
          </span>
          <span class="dossier-card__time">{{ formatRelative(project.updated_at) }}</span>
        </footer>
      </article>

      <div v-if="filteredProjects.length === 0" class="dossier-grid__empty">
        没有匹配的项目
      </div>
    </div>

    <UiTable
      v-else
      :columns="columns"
      :rows="filteredProjects"
      :sort-key="sortKey"
      :sort-dir="sortDir"
      clickable
      empty-text="没有匹配的项目"
      @sort="onSort"
      @row-click="router.push(`/projects/${$event.id}`)"
    >
      <template #cell-name="{ row }">
        <div class="cell-primary">
          <AppIcon name="folder" :size="15" class="cell-primary__icon" />
          <div class="cell-primary__text">
            <span class="project-card__name cell-primary__title">{{ row.name }}</span>
            <span v-if="row.description" class="cell-primary__sub">{{ row.description }}</span>
          </div>
        </div>
      </template>

      <template #cell-status="{ row }">
        <StatusBadge :status="row.status" kind="project" />
      </template>

      <template #cell-updated_at="{ row }">
        <span class="cell-muted">{{ formatRelative(row.updated_at) }}</span>
      </template>

      <template #cell-actions="{ row }">
        <div @click.stop>
          <EntityMenu
            :name="row.name"
            kind="project"
            :archived="row.status === 'archived'"
            @rename="renameProject(row, $event)"
            @toggle-archive="toggleProjectArchive(row)"
            @remove="removeProject(row)"
          />
        </div>
      </template>
    </UiTable>

    <NewProjectModal
      :open="newProjectOpen"
      @close="newProjectOpen = false"
      @created="onCreated"
    />
  </section>
</template>

<style scoped>
.index-page {
  display: flex;
  flex-direction: column;
  gap: var(--space-5);
}

.index-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: var(--space-4);
  padding-bottom: var(--space-5);
  border-bottom: 1px solid var(--rule);
}

.index-head__eyebrow {
  display: block;
  margin-bottom: 4px;
  font-family: var(--font-mono);
  font-size: 11px;
  letter-spacing: 0.1em;
  color: var(--tone-violet);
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
  transition: border-color var(--dur-1) var(--ease-soft), box-shadow var(--dur-2) var(--ease-out);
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

.index-seg {
  display: inline-flex;
  padding: 2px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--bg-sunken);
}

.index-seg__btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 5px 11px;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--text-muted);
  font-size: var(--text-xs);
  font-weight: 500;
  cursor: pointer;
  transition:
    background-color var(--dur-1) var(--ease-soft),
    color var(--dur-1) var(--ease-soft),
    box-shadow var(--dur-1) var(--ease-soft);
}

.index-seg__btn:hover {
  color: var(--text);
}

.index-seg__btn--active {
  background: var(--bg-paper);
  color: var(--text);
  font-weight: 600;
  box-shadow: var(--shadow-xs);
}

.index-bar__count {
  margin-left: auto;
  font-size: var(--text-xs);
  color: var(--text-muted);
}

/* --------------------- Editorial Project Grid ---------------------------- */

.dossier-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
  gap: 16px;
}

.dossier-card {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 20px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-lg);
  background: var(--bg-paper);
  box-shadow: var(--shadow-xs), var(--surface-edge);
  cursor: pointer;
  transition:
    border-color var(--dur-2) var(--ease-out),
    box-shadow var(--dur-2) var(--ease-out),
    transform var(--dur-2) var(--ease-spring);
}

.dossier-card:hover {
  border-color: var(--tone-violet-border);
  box-shadow: var(--shadow-md), var(--surface-edge);
  transform: translateY(-3px);
}

.dossier-card__top {
  display: flex;
  align-items: center;
  gap: 10px;
}

.dossier-card__icon {
  display: grid;
  place-items: center;
  width: 34px;
  height: 34px;
  border-radius: 10px;
  background: var(--tone-violet-soft);
  color: var(--tone-violet);
}

.dossier-card__menu {
  margin-left: auto;
}

.dossier-card__title {
  margin: 2px 0 0;
  font-size: 17px;
  font-weight: 600;
  color: var(--text);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.dossier-card__desc {
  margin: 0;
  flex: 1;
  font-size: var(--text-sm);
  line-height: 1.6;
  color: var(--text-muted);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.dossier-card__foot {
  display: flex;
  align-items: center;
  gap: 12px;
  padding-top: 12px;
  border-top: 1px solid var(--rule);
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.dossier-card__stat {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

.dossier-card__time {
  margin-left: auto;
  color: var(--text-faint);
}

.dossier-grid__empty {
  grid-column: 1 / -1;
  padding: 40px 16px;
  text-align: center;
  color: var(--text-muted);
  font-size: var(--text-sm);
}

.cell-primary {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.cell-primary__icon {
  color: var(--tone-violet);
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
  font-weight: 600;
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

.cell-muted {
  color: var(--text-muted);
}
</style>
