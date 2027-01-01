<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import AppIcon from '@/components/AppIcon.vue'
import {
  createTask,
  listFiles,
  listProjects,
  listSkills,
  listTasks,
  searchLibrary,
} from '@/api/endpoints'
import type { FileItem, LibrarySearchItem, Project, Skill, Task } from '@/api/types'
import { useAppStore } from '@/stores/app'

interface CommandItem {
  id: string
  group: string
  label: string
  meta?: string
  icon: string
  run: () => unknown
}

const props = defineProps<{ open: boolean }>()
const emit = defineEmits<{ close: [] }>()

const router = useRouter()
const app = useAppStore()

const query = ref('')
const activeIndex = ref(0)
const inputRef = ref<HTMLInputElement | null>(null)
const loadingData = ref(false)
const projects = ref<Project[]>([])
const tasks = ref<Task[]>([])
const files = ref<FileItem[]>([])
const skills = ref<Skill[]>([])
const contentHits = ref<LibrarySearchItem[]>([])
let contentSearchTimer: number | undefined

function clearContentSearchTimer(): void {
  if (contentSearchTimer !== undefined) {
    window.clearTimeout(contentSearchTimer)
    contentSearchTimer = undefined
  }
}

function close(): void {
  clearContentSearchTimer()
  emit('close')
}

async function fetchIndex(): Promise<void> {
  loadingData.value = true
  try {
    const [p, t, f, s] = await Promise.all([
      listProjects().catch(() => [] as Project[]),
      listTasks().catch(() => [] as Task[]),
      listFiles().catch(() => [] as FileItem[]),
      listSkills().catch(() => [] as Skill[]),
    ])
    projects.value = p
    tasks.value = t
    files.value = f
    skills.value = s
  } finally {
    loadingData.value = false
  }
}

async function quickNewTask(): Promise<void> {
  try {
    const task = await createTask({ title: '新任务' })
    close()
    void router.push(`/tasks/${task.id}`)
  } catch (err) {
    app.notifyError(err)
  }
}

const allItems = computed<CommandItem[]>(() => {
  const actions: CommandItem[] = [
    {
      id: 'act-new-task',
      group: '快捷操作',
      label: '新建全局任务',
      meta: '立即创建并进入工作台',
      icon: 'plus',
      run: quickNewTask,
    },
    {
      id: 'act-toggle-theme',
      group: '快捷操作',
      label: app.theme === 'light' ? '切换到 Obsidian Slate 暗色主题' : '切换到 Alabaster Studio 浅色主题',
      meta: '外观',
      icon: app.theme === 'light' ? 'moon' : 'sun',
      run: () => app.toggleTheme(),
    },
  ]

  const nav: CommandItem[] = [
    { id: 'nav-home', group: '导航', label: '今日', meta: '工作室桌面', icon: 'home', run: () => router.push('/') },
    { id: 'nav-tasks', group: '导航', label: '全部任务', meta: '任务索引', icon: 'flag', run: () => router.push('/tasks') },
    { id: 'nav-projects', group: '导航', label: '项目', meta: '项目档案', icon: 'folder', run: () => router.push('/projects') },
    { id: 'nav-library', group: '导航', label: '资料库', meta: '全局文件与知识库', icon: 'library', run: () => router.push('/library') },
    { id: 'nav-artifacts', group: '导航', label: '成果', meta: '全局成果馆', icon: 'layers', run: () => router.push('/artifacts') },
    { id: 'nav-skills', group: '导航', label: '技能库', meta: '全局 Skill', icon: 'sparkles', run: () => router.push('/skills') },
    { id: 'nav-tools', group: '导航', label: '工具库', meta: 'MCP 外部连接器', icon: 'plug', run: () => router.push('/tools') },
    { id: 'nav-settings', group: '导航', label: '设置', meta: '模型与工作空间', icon: 'settings', run: () => router.push('/settings') },
  ]

  const projectItems: CommandItem[] = projects.value.slice(0, 12).map((p) => ({
    id: `proj-${p.id}`,
    group: '项目',
    label: p.name,
    meta: p.status === 'archived' ? '已归档' : '项目档案',
    icon: 'folder',
    run: () => router.push(`/projects/${p.id}`),
  }))

  const taskItems: CommandItem[] = tasks.value.slice(0, 16).map((t) => ({
    id: `task-${t.id}`,
    group: '任务',
    label: t.title,
    meta: t.status === 'completed' ? '已完成' : '任务工作台',
    icon: 'flag',
    run: () => router.push(`/tasks/${t.id}`),
  }))

  const fileItems: CommandItem[] = files.value.slice(0, 12).map((f) => ({
    id: `file-${f.id}`,
    group: '资料库',
    label: f.filename,
    meta: f.file_type.toUpperCase(),
    icon: 'file',
    run: () => router.push({ path: '/library', query: { q: f.filename } }),
  }))

  const skillItems: CommandItem[] = skills.value.slice(0, 10).map((s) => ({
    id: `skill-${s.id}`,
    group: '技能库',
    label: s.name,
    meta: s.description || 'Skill',
    icon: 'sparkles',
    run: () => router.push('/skills'),
  }))

  return [...actions, ...nav, ...projectItems, ...taskItems, ...fileItems, ...skillItems]
})

const filtered = computed<CommandItem[]>(() => {
  const q = query.value.trim().toLowerCase()
  const contentItems: CommandItem[] = contentHits.value.map((hit) => ({
    id: `hit-${hit.chunk_id}`,
    group: '资料全文',
    label: `${hit.filename} · p.${hit.page_start}`,
    meta: hit.snippet.slice(0, 56).replace(/\s+/g, ' '),
    icon: 'search',
    run: () =>
      router.push({ path: '/library', query: { mode: 'content', q: query.value.trim() } }),
  }))
  if (!q) return allItems.value.slice(0, 18)
  const baseMatches = allItems.value
    .filter(
      (item) =>
        item.label.toLowerCase().includes(q) ||
        (item.meta && item.meta.toLowerCase().includes(q)) ||
        item.group.toLowerCase().includes(q),
    )
    .slice(0, 16)
  return [...baseMatches, ...contentItems]
})

const grouped = computed(() => {
  const groups: { name: string; items: { item: CommandItem; flatIndex: number }[] }[] = []
  const map = new Map<string, { name: string; items: { item: CommandItem; flatIndex: number }[] }>()
  filtered.value.forEach((item, flatIndex) => {
    let bucket = map.get(item.group)
    if (!bucket) {
      bucket = { name: item.group, items: [] }
      map.set(item.group, bucket)
      groups.push(bucket)
    }
    bucket.items.push({ item, flatIndex })
  })
  return groups
})

watch(filtered, () => {
  activeIndex.value = 0
})

watch(query, (val) => {
  clearContentSearchTimer()
  const trimmed = val.trim()
  if (trimmed.length < 2 || !props.open) {
    contentHits.value = []
    return
  }
  contentSearchTimer = window.setTimeout(async () => {
    contentSearchTimer = undefined
    try {
      const res = await searchLibrary({ query: trimmed, limit: 5 })
      if (props.open && query.value.trim() === trimmed) contentHits.value = res.items
    } catch {
      contentHits.value = []
    }
  }, 280)
})

watch(
  () => props.open,
  async (open) => {
    if (!open) {
      clearContentSearchTimer()
      return
    }
    query.value = ''
    activeIndex.value = 0
    void fetchIndex()
    await nextTick()
    inputRef.value?.focus()
  },
)

async function execute(item: CommandItem): Promise<void> {
  close()
  await item.run()
}

function onKeydown(event: KeyboardEvent): void {
  if (!props.open) return
  if (event.key === 'Escape') {
    event.preventDefault()
    close()
    return
  }
  if (event.key === 'ArrowDown') {
    event.preventDefault()
    if (filtered.value.length > 0) {
      activeIndex.value = (activeIndex.value + 1) % filtered.value.length
    }
    return
  }
  if (event.key === 'ArrowUp') {
    event.preventDefault()
    if (filtered.value.length > 0) {
      activeIndex.value = (activeIndex.value - 1 + filtered.value.length) % filtered.value.length
    }
    return
  }
  if (event.key === 'Enter') {
    event.preventDefault()
    const item = filtered.value[activeIndex.value]
    if (item) void execute(item)
  }
}

onMounted(() => {
  window.addEventListener('keydown', onKeydown)
})

onBeforeUnmount(() => {
  clearContentSearchTimer()
  window.removeEventListener('keydown', onKeydown)
})
</script>

<template>
  <Teleport to="body">
    <Transition name="palette">
      <div v-if="open" class="palette-backdrop" role="presentation" @click.self="close">
        <div class="palette" role="dialog" aria-modal="true" aria-label="命令面板">
          <div class="palette__search">
            <AppIcon name="search" :size="16" class="palette__search-icon" />
            <input
              ref="inputRef"
              v-model="query"
              type="text"
              class="palette__input"
              placeholder="搜索页面、项目、任务、资料、技能或切换外观…"
              aria-label="命令搜索"
            />
            <span v-if="loadingData" class="spinner spinner--sm" aria-hidden="true" />
            <kbd class="palette__kbd">ESC</kbd>
          </div>

          <div class="palette__body">
            <div v-if="grouped.length === 0" class="palette__empty">
              没有匹配「{{ query }}」的结果
            </div>
            <template v-else>
              <section v-for="group in grouped" :key="group.name" class="palette__group">
                <div class="palette__group-title">{{ group.name }}</div>
                <ul class="palette__list">
                  <li v-for="entry in group.items" :key="entry.item.id">
                    <button
                      type="button"
                      class="palette__item"
                      :class="{ 'palette__item--active': entry.flatIndex === activeIndex }"
                      @mouseenter="activeIndex = entry.flatIndex"
                      @click="execute(entry.item)"
                    >
                      <span class="palette__item-icon-wrap">
                        <AppIcon :name="entry.item.icon" :size="14" class="palette__item-icon" />
                      </span>
                      <span class="palette__item-label">{{ entry.item.label }}</span>
                      <span v-if="entry.item.meta" class="palette__item-meta">{{ entry.item.meta }}</span>
                      <AppIcon
                        v-if="entry.flatIndex === activeIndex"
                        name="arrow-up-right"
                        :size="13"
                        class="palette__item-go"
                      />
                    </button>
                  </li>
                </ul>
              </section>
            </template>
          </div>

          <footer class="palette__foot">
            <span><kbd class="palette__kbd">↑</kbd> <kbd class="palette__kbd">↓</kbd> 选择</span>
            <span><kbd class="palette__kbd">Enter</kbd> 执行</span>
            <span class="palette__foot-right">命令面板</span>
          </footer>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.palette-backdrop {
  position: fixed;
  inset: 0;
  z-index: var(--z-modal);
  display: flex;
  align-items: flex-start;
  justify-content: center;
  padding: 12vh var(--space-4) var(--space-6);
  background: var(--backdrop-scrim);
  backdrop-filter: blur(8px);
  -webkit-backdrop-filter: blur(8px);
}

.palette {
  width: 100%;
  max-width: 600px;
  border: 1px solid var(--rule-strong);
  border-radius: var(--radius-xl);
  background: var(--bg-elevated);
  box-shadow: var(--shadow-lg), var(--surface-edge);
  overflow: hidden;
}

.palette__search {
  display: flex;
  align-items: center;
  gap: 11px;
  padding: 14px 16px;
  border-bottom: 1px solid var(--rule);
}

.palette__search-icon {
  color: var(--accent);
  flex-shrink: 0;
}

.palette__input {
  flex: 1;
  min-width: 0;
  border: 0;
  background: transparent;
  color: var(--text);
  font-size: 15px;
  outline: none;
}

.palette__input::placeholder {
  color: var(--text-faint);
}

.palette__body {
  max-height: 400px;
  overflow-y: auto;
  padding: 8px;
}

.palette__empty {
  padding: 36px 16px;
  text-align: center;
  font-size: var(--text-sm);
  color: var(--text-muted);
}

.palette__group + .palette__group {
  margin-top: 8px;
  padding-top: 8px;
  border-top: 1px solid var(--rule);
}

.palette__group-title {
  padding: 4px 10px 6px;
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.05em;
  color: var(--text-faint);
}

.palette__list {
  list-style: none;
  margin: 0;
  padding: 0;
}

.palette__item {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  padding: 8px 10px;
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--text-secondary);
  font-size: var(--text-sm);
  text-align: left;
  cursor: pointer;
  transition:
    background-color 110ms var(--ease-soft),
    color 110ms var(--ease-soft);
}

.palette__item--active {
  background: var(--accent-soft);
  color: var(--text);
}

.palette__item-icon-wrap {
  display: grid;
  place-items: center;
  width: 26px;
  height: 26px;
  border-radius: 7px;
  background: var(--bg-subtle);
  color: var(--text-muted);
  flex-shrink: 0;
}

.palette__item--active .palette__item-icon-wrap {
  background: var(--bg-paper);
  color: var(--accent);
  box-shadow: var(--shadow-xs);
}

.palette__item-label {
  flex: 1;
  min-width: 0;
  font-weight: 500;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.palette__item-meta {
  flex-shrink: 0;
  max-width: 170px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.palette__item-go {
  color: var(--accent);
  flex-shrink: 0;
}

.palette__foot {
  display: flex;
  align-items: center;
  gap: var(--space-4);
  padding: 9px 16px;
  border-top: 1px solid var(--rule);
  background: var(--bg-subtle);
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.palette__foot-right {
  margin-left: auto;
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--text-faint);
}

.palette__kbd {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 22px;
  height: 20px;
  padding: 0 5px;
  border: 1px solid var(--rule-strong);
  border-radius: var(--radius-xs);
  background: var(--bg-paper);
  font-family: var(--font-mono);
  font-size: 10.5px;
  color: var(--text-muted);
}

.palette-enter-active,
.palette-leave-active {
  transition: opacity 180ms var(--ease-soft);
}

.palette-enter-from,
.palette-leave-to {
  opacity: 0;
}

.palette-enter-active .palette {
  transition: transform 240ms var(--ease-spring);
}

.palette-leave-active .palette {
  transition: transform 150ms var(--ease-soft);
}

.palette-enter-from .palette,
.palette-leave-to .palette {
  transform: translateY(-12px) scale(0.96);
}
</style>
