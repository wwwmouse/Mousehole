<script setup lang="ts">
import AppIcon from '@/components/AppIcon.vue'
import UiBadge from '@/components/ui/UiBadge.vue'
import type { FileItem, Project, Task } from '@/api/types'
import { fileTypeLabel, formatBytes, formatRelative } from '@/utils/format'
import {
  fileRowSourceLabel,
  type FileFilter,
  type FileRow,
} from '@/utils/taskFiles'
import type { TaskNavGroup } from '@/utils/taskNav'

defineProps<{
  task: Task
  project: Project | null
  totalAvailable: number
  projectCount: number
  extraCount: number
  excludedCount: number
  fileFilter: FileFilter
  visibleFileRows: FileRow[]
  fileContextError: string | null
  fileActionBusy: string | null
  addingFiles: boolean
  navGlobalTasks: Task[]
  navProjectGroups: TaskNavGroup[]
}>()

const emit = defineEmits<{
  'update:fileFilter': [filter: FileFilter]
  'open-picker': []
  'open-url-import': []
  'retry-files': []
  'preview-file': [file: FileItem]
  'file-action': [row: FileRow]
}>()

const filters: { id: FileFilter; label: string }[] = [
  { id: 'all', label: '全部' },
  { id: 'project_inherited', label: '继承' },
  { id: 'task_added', label: '引用' },
  { id: 'excluded', label: '排除' },
]

function filterCount(
  id: FileFilter,
  total: number,
  proj: number,
  extra: number,
  excl: number,
): number {
  if (id === 'all') return total + excl
  if (id === 'project_inherited') return proj
  if (id === 'task_added') return extra
  return excl
}
</script>

<template>
  <aside class="sources-pane" aria-label="任务资料与切换">
    <section class="sources-section">
      <header class="sources-head">
        <div class="sources-head__title">
          <span>可用资料</span>
          <UiBadge tone="accent" mono>{{ totalAvailable }}</UiBadge>
        </div>
        <div class="sources-head__actions">
          <button
            type="button"
            class="btn btn--ghost btn--sm"
            title="抓取公开网页链接并加入当前任务"
            @click="emit('open-url-import')"
          >
            <AppIcon name="globe" :size="13" />
            网页
          </button>
          <button
            type="button"
            class="btn btn--ghost btn--sm"
            :disabled="addingFiles"
            title="从资料库引入文件"
            @click="emit('open-picker')"
          >
            <AppIcon name="plus" :size="13" />
            引入
          </button>
        </div>
      </header>

      <div
        v-if="projectCount + extraCount + excludedCount > 0"
        class="sources-meter"
        role="img"
        aria-label="当前任务资料构成"
      >
        <span
          v-if="projectCount > 0"
          class="sources-meter__seg sources-meter__seg--project"
          :style="{ flexGrow: projectCount }"
          :title="`项目继承：${projectCount} 份`"
        />
        <span
          v-if="extraCount > 0"
          class="sources-meter__seg sources-meter__seg--extra"
          :style="{ flexGrow: extraCount }"
          :title="`任务引用：${extraCount} 份`"
        />
        <span
          v-if="excludedCount > 0"
          class="sources-meter__seg sources-meter__seg--excluded"
          :style="{ flexGrow: excludedCount }"
          :title="`已排除：${excludedCount} 份`"
        />
      </div>

      <div class="sources-filters" role="tablist" aria-label="资料筛选">
        <button
          v-for="item in filters"
          :key="item.id"
          type="button"
          class="sources-filter"
          :class="{ 'sources-filter--active': fileFilter === item.id }"
          @click="emit('update:fileFilter', item.id)"
        >
          {{ item.label }}
          <span class="num">
            {{ filterCount(item.id, totalAvailable, projectCount, extraCount, excludedCount) }}
          </span>
        </button>
      </div>

      <div v-if="fileContextError" class="sources-error">
        <span>{{ fileContextError }}</span>
        <button type="button" class="btn btn--ghost btn--sm" @click="emit('retry-files')">重试</button>
      </div>

      <div v-else-if="visibleFileRows.length === 0" class="sources-empty">
        {{
          !project && fileFilter === 'project_inherited'
            ? '全局任务无项目继承文件'
            : '当前分类暂无资料'
        }}
      </div>

      <ul v-else class="sources-list">
        <li
          v-for="row in visibleFileRows"
          :key="row.file.id"
          class="sources-item"
          :class="{ 'sources-item--excluded': row.source === 'excluded' }"
        >
          <button
            type="button"
            class="file-item__main--button sources-item__btn"
            @click="emit('preview-file', row.file)"
          >
            <AppIcon name="file" :size="14" class="sources-item__icon" />
            <span class="sources-item__body">
              <span class="sources-item__name" :title="row.file.filename">
                {{ row.file.filename }}
              </span>
              <span class="sources-item__meta">
                {{ fileTypeLabel(row.file.file_type) }} · {{ formatBytes(row.file.size) }} · {{ fileRowSourceLabel(row.source) }}
              </span>
            </span>
          </button>
          <button
            type="button"
            class="sources-item__action"
            :disabled="fileActionBusy === row.file.id"
            :title="row.source === 'excluded' ? '恢复' : row.source === 'task_added' ? '移除' : '排除'"
            @click="emit('file-action', row)"
          >
            <span v-if="fileActionBusy === row.file.id" class="spinner spinner--sm" />
            <template v-else>
              {{ row.source === 'excluded' ? '恢复' : row.source === 'task_added' ? '移除' : '排除' }}
            </template>
          </button>
        </li>
      </ul>
    </section>

    <section class="sources-nav">
      <header class="sources-head sources-head--sub">
        <span class="sources-head__title">任务切换</span>
        <RouterLink to="/tasks" class="sources-nav__all">全部</RouterLink>
      </header>

      <details
        v-if="navGlobalTasks.length"
        class="nav-group"
        :open="!task.project_id"
      >
        <summary class="nav-group__head">
          <span class="nav-group__name">全局任务</span>
          <span class="nav-group__count num">{{ navGlobalTasks.length }}</span>
        </summary>
        <RouterLink
          v-for="item in navGlobalTasks"
          :key="item.id"
          :to="`/tasks/${item.id}`"
          class="nav-task"
          :class="{ 'nav-task--active': item.id === task.id }"
        >
          <span class="nav-task__title">{{ item.title }}</span>
          <span class="nav-task__time num">
            {{ item.last_message_at ? formatRelative(item.last_message_at) : '' }}
          </span>
        </RouterLink>
      </details>

      <details
        v-for="group in navProjectGroups"
        :key="group.projectId"
        class="nav-group"
        :open="group.projectId === task.project_id"
      >
        <summary class="nav-group__head">
          <span class="nav-group__name">{{ group.projectName }}</span>
          <span class="nav-group__count num">{{ group.tasks.length }}</span>
        </summary>
        <RouterLink
          v-for="item in group.tasks"
          :key="item.id"
          :to="`/tasks/${item.id}`"
          class="nav-task"
          :class="{ 'nav-task--active': item.id === task.id }"
        >
          <span class="nav-task__title">{{ item.title }}</span>
          <span class="nav-task__time num">
            {{ item.last_message_at ? formatRelative(item.last_message_at) : '' }}
          </span>
        </RouterLink>
      </details>
    </section>
  </aside>
</template>

<style scoped>
.sources-pane {
  display: flex;
  flex-direction: column;
  width: 268px;
  flex-shrink: 0;
  height: 100%;
  border-right: 1px solid var(--rule);
  background: var(--bg-sunken);
  overflow: hidden;
}

.sources-section {
  flex: 1 1 56%;
  min-height: 0;
  display: flex;
  flex-direction: column;
  padding: 12px 12px 10px;
  overflow: hidden;
}

.sources-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 10px;
}

.sources-head__title {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--text-secondary);
  letter-spacing: 0.02em;
}

.sources-head__actions {
  display: inline-flex;
  align-items: center;
  gap: 2px;
}

.sources-meter {
  display: flex;
  gap: 2px;
  height: 4px;
  margin-bottom: 10px;
  border-radius: var(--radius-pill);
  background: var(--rule);
  overflow: hidden;
}

.sources-meter__seg {
  min-width: 4px;
  height: 100%;
  transition: flex-grow var(--dur-2) var(--ease-out);
}

.sources-meter__seg--project {
  background: var(--tone-teal);
}

.sources-meter__seg--extra {
  background: var(--accent);
}

.sources-meter__seg--excluded {
  background: var(--rule-hi);
}

.sources-filters {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin-bottom: 10px;
}

.sources-filter {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 3px 7px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-xs);
  background: transparent;
  color: var(--text-muted);
  font-size: var(--text-xs);
  cursor: pointer;
}

.sources-filter:hover {
  color: var(--text);
  border-color: var(--rule-strong);
}

.sources-filter--active {
  border-color: var(--accent-border);
  background: var(--accent-soft);
  color: var(--accent-hover);
}

.sources-list {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.sources-item {
  display: flex;
  align-items: center;
  gap: 4px;
  border-radius: var(--radius-sm);
  transition: background var(--dur-1) var(--ease-soft);
}

.sources-item:hover {
  background: var(--bg-hover);
}

.sources-item--excluded {
  opacity: 0.55;
}

.sources-item__btn {
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 7px 6px;
  border: 0;
  background: transparent;
  text-align: left;
  cursor: pointer;
}

.sources-item__icon {
  margin-top: 2px;
  color: var(--text-faint);
  flex-shrink: 0;
}

.sources-item:hover .sources-item__icon {
  color: var(--accent);
}

.sources-item__body {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 1px;
}

.sources-item__name {
  font-size: var(--text-sm);
  color: var(--text);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.sources-item__meta {
  font-size: var(--text-xs);
  color: var(--text-faint);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.sources-item__action {
  flex-shrink: 0;
  padding: 3px 6px;
  margin-right: 4px;
  border: 0;
  border-radius: var(--radius-xs);
  background: transparent;
  color: var(--text-faint);
  font-size: var(--text-xs);
  cursor: pointer;
}

.sources-item__action:hover {
  background: var(--bg-active);
  color: var(--text);
}

.sources-empty,
.sources-error {
  padding: 16px 8px;
  font-size: var(--text-xs);
  color: var(--text-muted);
  text-align: center;
}

.sources-error {
  display: flex;
  flex-direction: column;
  gap: 6px;
  align-items: center;
  color: var(--danger);
}

/* ------------------------------- task switcher --------------------------- */

.sources-nav {
  flex: 0 1 44%;
  min-height: 120px;
  overflow-y: auto;
  padding: 12px;
  border-top: 1px solid var(--rule);
}

.sources-nav__all {
  font-size: var(--text-xs);
  color: var(--text-faint);
}

.sources-nav__all:hover {
  color: var(--accent-hover);
}

.nav-group {
  margin-bottom: 6px;
}

.nav-group__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  padding: 5px 4px;
  font-size: var(--text-xs);
  color: var(--text-muted);
  cursor: pointer;
  list-style: none;
}

.nav-group__head::-webkit-details-marker {
  display: none;
}

.nav-group__name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-weight: 500;
}

.nav-group__count {
  color: var(--text-faint);
}

.nav-task {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  padding: 6px 8px;
  border-radius: var(--radius-xs);
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.nav-task:hover {
  background: var(--bg-hover);
  color: var(--text);
}

.nav-task--active {
  background: var(--accent-soft);
  color: var(--text);
  font-weight: 500;
}

.nav-task__title {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.nav-task__time {
  flex-shrink: 0;
  color: var(--text-faint);
}
</style>
