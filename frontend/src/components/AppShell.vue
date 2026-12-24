<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import ActivityCenter from '@/components/ActivityCenter.vue'
import AppIcon from '@/components/AppIcon.vue'
import CommandPalette from '@/components/CommandPalette.vue'
import UiTooltip from '@/components/ui/UiTooltip.vue'
import { createTask } from '@/api/endpoints'
import { useAppStore } from '@/stores/app'

interface NavItem {
  label: string
  to: string
  icon: string
  tone?: 'accent' | 'teal' | 'emerald' | 'violet'
}

const workNav: NavItem[] = [
  { label: '今日', to: '/', icon: 'home', tone: 'accent' },
  { label: '全部任务', to: '/tasks', icon: 'flag', tone: 'accent' },
  { label: '项目', to: '/projects', icon: 'folder', tone: 'violet' },
]

const assetNav: NavItem[] = [
  { label: '资料库', to: '/library', icon: 'library', tone: 'teal' },
  { label: '成果', to: '/artifacts', icon: 'layers', tone: 'emerald' },
  { label: '技能库', to: '/skills', icon: 'sparkles', tone: 'violet' },
  { label: '工具库', to: '/tools', icon: 'plug', tone: 'teal' },
]

const app = useAppStore()
const route = useRoute()
const router = useRouter()

const workspaceOpen = ref(false)
const workspaceRef = ref<HTMLElement | null>(null)
const quickCreating = ref(false)

const isTaskRoute = computed(() => route.name === 'task')

/**
 * In Task Workbench mode, collapse the global sidebar to a slim icon rail
 * by default unless the user toggles it during the session — avoids nested
 * dual-sidebar claustrophobia.
 */
const taskRailExpanded = ref(false)
const effectiveCollapsed = computed(() =>
  isTaskRoute.value ? !taskRailExpanded.value : app.sidebarCollapsed,
)

function handleSidebarToggle(): void {
  if (isTaskRoute.value) {
    taskRailExpanded.value = !taskRailExpanded.value
  } else {
    app.toggleSidebar()
  }
}

const pageTitle = computed(() => {
  const title = route.meta.title
  return typeof title === 'string' ? title : 'mousehole'
})

const workspaceLabel = computed(() => {
  if (app.workspaceState === 'loading') return '加载工作空间…'
  if (app.workspaceState === 'error') return '工作空间不可用'
  return app.currentWorkspace?.name ?? '未命名工作空间'
})

const workspaceStateLabel = computed(() => {
  if (app.workspaceState === 'loading') return '连接中'
  if (app.workspaceState === 'error') return '不可用'
  return '本地就绪'
})

function isActive(item: NavItem): boolean {
  if (item.to === '/') return route.path === '/'
  return route.path.startsWith(item.to)
}

function onGlobalKeydown(event: KeyboardEvent): void {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
    event.preventDefault()
    app.toggleCommandPalette()
  }
  if (event.key === 'Escape' && workspaceOpen.value) {
    workspaceOpen.value = false
  }
}

function onPointerDown(event: PointerEvent): void {
  if (!workspaceOpen.value) return
  const target = event.target as Node | null
  if (target && workspaceRef.value?.contains(target)) return
  workspaceOpen.value = false
}

watch(
  () => route.fullPath,
  () => {
    workspaceOpen.value = false
  },
)

async function createQuickTask(): Promise<void> {
  if (quickCreating.value) return
  quickCreating.value = true
  try {
    const task = await createTask({ title: '未命名任务' })
    app.notify('success', '任务已创建')
    void router.push({ name: 'task', params: { id: task.id } })
  } catch (err) {
    app.notifyError(err)
  } finally {
    quickCreating.value = false
  }
}

onMounted(() => {
  void app.loadWorkspace()
  window.addEventListener('keydown', onGlobalKeydown)
  document.addEventListener('pointerdown', onPointerDown)
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', onGlobalKeydown)
  document.removeEventListener('pointerdown', onPointerDown)
})
</script>

<template>
  <div
    class="app-shell"
    :class="{
      'app-shell--collapsed': effectiveCollapsed,
      'app-shell--task': isTaskRoute,
    }"
  >
    <aside class="sidebar">
      <div class="sidebar-brand">
        <RouterLink to="/" class="brand-link" aria-label="mousehole 首页">
          <span class="brand-badge">
            <svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true">
              <path
                d="M6 19v-7a6 6 0 0 1 12 0v7"
                fill="none"
                stroke="currentColor"
                stroke-width="2"
                stroke-linecap="round"
              />
              <circle cx="12" cy="14" r="2.6" fill="var(--accent)" />
            </svg>
          </span>
          <span class="brand-copy">
            <span class="brand-name font-display">mousehole</span>
          </span>
        </RouterLink>
        <UiTooltip :content="effectiveCollapsed ? '展开侧边栏' : '收起侧边栏'" side="right">
          <button
            type="button"
            class="sidebar-collapse"
            :aria-label="effectiveCollapsed ? '展开侧边栏' : '收起侧边栏'"
            @click="handleSidebarToggle"
          >
            <AppIcon name="panel" :size="15" />
          </button>
        </UiTooltip>
      </div>

      <nav class="sidebar-nav" aria-label="主导航">
        <UiTooltip content="新建任务" side="right" :disabled="!effectiveCollapsed">
          <button
            type="button"
            class="sidebar-quick-btn"
            :disabled="quickCreating"
            @click="createQuickTask"
          >
            <AppIcon name="plus" :size="16" />
            <span class="sidebar-quick-btn__label">{{ quickCreating ? '创建中…' : '新建任务' }}</span>
          </button>
        </UiTooltip>

        <div class="nav-group">
          <div class="nav-group__label">工作台</div>
          <UiTooltip
            v-for="item in workNav"
            :key="item.to"
            :content="item.label"
            side="right"
            :disabled="!effectiveCollapsed"
          >
            <RouterLink
              :to="item.to"
              class="nav-item"
              :class="[
                { 'nav-item--active': isActive(item) },
                item.tone ? `nav-item--${item.tone}` : '',
              ]"
            >
              <span class="nav-item__icon"><AppIcon :name="item.icon" :size="18" /></span>
              <span class="nav-item__label">{{ item.label }}</span>
            </RouterLink>
          </UiTooltip>
        </div>

        <div class="nav-group">
          <div class="nav-group__label">知识资产</div>
          <UiTooltip
            v-for="item in assetNav"
            :key="item.to"
            :content="item.label"
            side="right"
            :disabled="!effectiveCollapsed"
          >
            <RouterLink
              :to="item.to"
              class="nav-item"
              :class="[
                { 'nav-item--active': isActive(item) },
                item.tone ? `nav-item--${item.tone}` : '',
              ]"
            >
              <span class="nav-item__icon"><AppIcon :name="item.icon" :size="18" /></span>
              <span class="nav-item__label">{{ item.label }}</span>
            </RouterLink>
          </UiTooltip>
        </div>
      </nav>

      <div class="sidebar-footer">
        <UiTooltip content="设置" side="right" :disabled="!effectiveCollapsed">
          <RouterLink
            to="/settings"
            class="nav-item"
            :class="{ 'nav-item--active': route.path.startsWith('/settings') }"
          >
            <span class="nav-item__icon"><AppIcon name="settings" :size="18" /></span>
            <span class="nav-item__label">设置</span>
          </RouterLink>
        </UiTooltip>

        <div ref="workspaceRef" class="ws-box">
          <Transition name="pop">
            <div v-if="workspaceOpen" class="ws-popover" role="dialog" aria-label="工作空间信息">
              <div class="ws-popover__head">
                <span class="ws-popover__eyebrow">工作空间</span>
                <span class="ws-popover__state" :data-state="app.workspaceState">
                  <span class="ws-dot" :data-state="app.workspaceState" />
                  {{ workspaceStateLabel }}
                </span>
              </div>
              <p class="ws-popover__name">{{ workspaceLabel }}</p>
              <p class="ws-popover__meta">本地优先 · 数据仅存本机</p>
              <button
                type="button"
                class="ws-popover__btn"
                @click="router.push('/settings'); workspaceOpen = false"
              >
                管理模型与工作空间
                <AppIcon name="chevron-right" :size="13" />
              </button>
            </div>
          </Transition>

          <UiTooltip :content="workspaceLabel" side="right" :disabled="!effectiveCollapsed || workspaceOpen">
            <button
              type="button"
              class="ws-chip"
              :aria-expanded="workspaceOpen"
              @click="workspaceOpen = !workspaceOpen"
            >
              <span class="ws-dot" :data-state="app.workspaceState" aria-hidden="true" />
              <span class="ws-chip__name">{{ workspaceLabel }}</span>
            </button>
          </UiTooltip>
        </div>
      </div>
    </aside>

    <div class="app-main">
      <header v-if="!isTaskRoute" class="topbar">
        <div class="topbar-left">
          <UiTooltip :content="effectiveCollapsed ? '展开侧边栏' : '收起侧边栏'" side="bottom">
            <button
              type="button"
              class="topbar-toggle"
              :aria-label="effectiveCollapsed ? '展开侧边栏' : '收起侧边栏'"
              @click="handleSidebarToggle"
            >
              <AppIcon name="panel" :size="15" />
            </button>
          </UiTooltip>
          <nav class="topbar-crumbs" aria-label="位置">
            <span class="topbar-workspace">{{ workspaceLabel }}</span>
            <span class="topbar-sep" aria-hidden="true">/</span>
            <span class="topbar-title">{{ pageTitle }}</span>
          </nav>
        </div>

        <div class="topbar-right">
          <UiTooltip content="打开命令面板 (Ctrl+K)" side="bottom">
            <button
              type="button"
              class="cmd-trigger"
              @click="app.openCommandPalette()"
            >
              <AppIcon name="search" :size="13" />
              <span class="cmd-trigger__text">搜索或快速跳转…</span>
              <kbd class="cmd-trigger__kbd">Ctrl K</kbd>
            </button>
          </UiTooltip>

          <ActivityCenter />

          <UiTooltip
            :content="app.theme === 'light' ? '切换到暗色主题' : '切换到浅色主题'"
            side="bottom"
          >
            <button
              type="button"
              class="theme-toggle"
              :aria-label="app.theme === 'light' ? '切换到暗色主题' : '切换到浅色主题'"
              @click="app.toggleTheme()"
            >
              <Transition name="theme-icon" mode="out-in">
                <AppIcon
                  v-if="app.theme === 'light'"
                  key="moon"
                  name="moon"
                  :size="15"
                />
                <AppIcon
                  v-else
                  key="sun"
                  name="sun"
                  :size="15"
                />
              </Transition>
            </button>
          </UiTooltip>
        </div>
      </header>

      <main class="app-content" :class="{ 'app-content--task': isTaskRoute }">
        <slot />
      </main>
    </div>

    <CommandPalette :open="app.commandPaletteOpen" @close="app.closeCommandPalette()" />
  </div>
</template>

<style scoped>
.app-shell {
  display: flex;
  min-height: 100vh;
}

.app-shell--task {
  height: 100vh;
  max-height: 100vh;
  overflow: hidden;
}

/* ------------------------------- sidebar --------------------------------- */

.sidebar {
  position: sticky;
  top: 0;
  display: flex;
  flex-direction: column;
  width: var(--sidebar-width);
  height: 100vh;
  flex-shrink: 0;
  border-right: 1px solid var(--rule);
  background: var(--bg-sunken);
  transition:
    width 240ms var(--ease-out),
    background-color var(--dur-2) var(--ease-soft);
  z-index: var(--z-sticky);
}

.app-shell--collapsed .sidebar {
  width: var(--sidebar-collapsed-width);
}

.sidebar-brand {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  height: var(--topbar-height);
  padding: 0 12px 0 14px;
  border-bottom: 1px solid var(--rule);
}

.brand-link {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.brand-badge {
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  flex-shrink: 0;
  border: 1px solid var(--rule-strong);
  border-radius: 9px;
  background: var(--bg-paper);
  color: var(--text);
  box-shadow: var(--shadow-xs);
  transition:
    transform var(--dur-2) var(--ease-spring),
    border-color var(--dur-1) var(--ease-soft);
}

.brand-link:hover .brand-badge {
  transform: scale(1.06);
  border-color: var(--accent-border);
}

.brand-copy {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.brand-name {
  font-size: 20px;
  line-height: 1;
  color: var(--text);
}

.sidebar-collapse {
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  border: 0;
  border-radius: var(--radius-xs);
  background: transparent;
  color: var(--text-muted);
  cursor: pointer;
  transition:
    background-color var(--dur-1) var(--ease-soft),
    color var(--dur-1) var(--ease-soft);
}

.sidebar-collapse:hover {
  background: var(--bg-hover);
  color: var(--text);
}

.app-shell--collapsed .brand-copy,
.app-shell--collapsed .sidebar-collapse,
.app-shell--collapsed .sidebar-quick-btn__label,
.app-shell--collapsed .nav-group__label,
.app-shell--collapsed .nav-item__label,
.app-shell--collapsed .ws-chip__name {
  display: none;
}

.app-shell--collapsed .sidebar-quick-btn {
  justify-content: center;
  padding: 0;
}

.app-shell--collapsed .sidebar-brand {
  justify-content: center;
  padding: 0;
}

/* ------------------------------- nav ------------------------------------- */

.sidebar-nav {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 18px 12px;
  display: flex;
  flex-direction: column;
  gap: 24px;
}

.sidebar-quick-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  height: 40px;
  padding: 0 14px;
  border: 1px solid var(--accent-border);
  border-radius: var(--radius-sm);
  background: var(--accent-soft);
  color: var(--accent);
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
  transition:
    background-color var(--dur-1) var(--ease-soft),
    border-color var(--dur-1) var(--ease-soft),
    transform var(--dur-1) var(--ease-spring);
}

.sidebar-quick-btn:hover:not(:disabled) {
  background: var(--accent-soft-strong);
  border-color: var(--accent);
}

.sidebar-quick-btn:active:not(:disabled) {
  transform: scale(0.98);
}

.sidebar-quick-btn:disabled {
  opacity: 0.6;
  cursor: wait;
}

.nav-group {
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.nav-group__label {
  padding: 0 12px 6px;
  font-size: 12px;
  font-weight: 600;
  letter-spacing: 0.05em;
  color: var(--text-muted);
}

.nav-item {
  position: relative;
  display: flex;
  align-items: center;
  gap: 12px;
  height: 42px;
  padding: 0 12px;
  border-radius: var(--radius-sm);
  color: var(--text-secondary);
  font-size: 14.5px;
  font-weight: 500;
  transition:
    background-color var(--dur-1) var(--ease-soft),
    color var(--dur-1) var(--ease-soft),
    box-shadow var(--dur-2) var(--ease-out),
    transform var(--dur-1) var(--ease-spring);
}

.app-shell--collapsed .nav-item {
  justify-content: center;
  padding: 0;
}

.nav-item:hover {
  background: var(--bg-hover);
  color: var(--text);
}

.nav-item:active {
  transform: scale(0.98);
}

.nav-item--active {
  background: var(--bg-paper);
  color: var(--text);
  font-weight: 600;
  box-shadow: var(--shadow-xs), 0 0 0 1px var(--rule);
}

.nav-item--active::before {
  content: '';
  position: absolute;
  left: 0;
  top: 8px;
  bottom: 8px;
  width: 3px;
  border-radius: 0 3px 3px 0;
  background: var(--accent);
}

.nav-item--active.nav-item--emerald::before {
  background: var(--tone-emerald);
}

.nav-item--active.nav-item--teal::before {
  background: var(--tone-teal);
}

.nav-item--active.nav-item--violet::before {
  background: var(--tone-violet);
}

.nav-item__icon {
  display: grid;
  place-items: center;
  flex-shrink: 0;
  color: var(--text-muted);
  transition: color var(--dur-1) var(--ease-soft);
}

.nav-item:hover .nav-item__icon {
  color: var(--text);
}

.nav-item--active .nav-item__icon {
  color: var(--accent);
}

.nav-item--active.nav-item--emerald .nav-item__icon {
  color: var(--tone-emerald);
}

.nav-item--active.nav-item--teal .nav-item__icon {
  color: var(--tone-teal);
}

.nav-item--active.nav-item--violet .nav-item__icon {
  color: var(--tone-violet);
}

/* ------------------------------- footer ---------------------------------- */

.sidebar-footer {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 12px;
  border-top: 1px solid var(--rule);
}

.ws-box {
  position: relative;
}

.ws-chip {
  display: flex;
  align-items: center;
  gap: 9px;
  width: 100%;
  height: 40px;
  padding: 0 12px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--bg-paper);
  color: var(--text-secondary);
  font-size: 13px;
  font-weight: 500;
  text-align: left;
  cursor: pointer;
  box-shadow: var(--shadow-xs);
  transition:
    border-color var(--dur-1) var(--ease-soft),
    color var(--dur-1) var(--ease-soft),
    box-shadow var(--dur-1) var(--ease-soft);
}

.app-shell--collapsed .ws-chip {
  justify-content: center;
  padding: 0;
}

.ws-chip:hover {
  border-color: var(--rule-strong);
  color: var(--text);
  box-shadow: var(--shadow-sm);
}

.ws-chip__name {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.ws-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  flex-shrink: 0;
  background: var(--success);
  box-shadow: 0 0 0 3px var(--success-soft);
}

.ws-dot[data-state='loading'] {
  background: var(--warning);
  box-shadow: 0 0 0 3px var(--warning-soft);
  animation: pulse-soft 1.4s ease-in-out infinite;
}

.ws-dot[data-state='error'] {
  background: var(--danger);
  box-shadow: 0 0 0 3px var(--danger-soft);
}

.ws-popover {
  position: absolute;
  left: 0;
  bottom: calc(100% + 10px);
  width: 236px;
  padding: 14px;
  border: 1px solid var(--rule-strong);
  border-radius: var(--radius-lg);
  background: var(--bg-elevated);
  box-shadow: var(--shadow-lg), var(--surface-edge);
  z-index: var(--z-popover);
}

.ws-popover__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.ws-popover__state {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--text-secondary);
}

.ws-popover__name {
  margin: 8px 0 2px;
  font-size: var(--text-base);
  font-weight: 600;
  color: var(--text);
}

.ws-popover__meta {
  margin: 0 0 12px;
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.ws-popover__btn {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 100%;
  padding: 8px 10px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--bg-subtle);
  color: var(--text-secondary);
  font-size: var(--text-xs);
  font-weight: 500;
  cursor: pointer;
  transition:
    background-color var(--dur-1) var(--ease-soft),
    border-color var(--dur-1) var(--ease-soft),
    color var(--dur-1) var(--ease-soft);
}

.ws-popover__btn:hover {
  border-color: var(--rule-strong);
  background: var(--bg-hover);
  color: var(--text);
}

/* ------------------------------- main / topbar --------------------------- */

.app-main {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
}

.app-shell--task .app-main {
  height: 100vh;
  max-height: 100vh;
  min-height: 0;
  overflow: hidden;
}

.topbar {
  position: sticky;
  top: 0;
  z-index: var(--z-topbar);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-4);
  height: var(--topbar-height);
  padding: 0 var(--gutter);
  border-bottom: 1px solid var(--rule);
  background: var(--bg-glass);
  backdrop-filter: blur(16px) saturate(140%);
  -webkit-backdrop-filter: blur(16px) saturate(140%);
}

.topbar-left,
.topbar-right {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.topbar-toggle {
  display: none;
  place-items: center;
  width: 30px;
  height: 30px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--bg-paper);
  color: var(--text-muted);
  cursor: pointer;
  transition:
    color var(--dur-1) var(--ease-soft),
    border-color var(--dur-1) var(--ease-soft);
}

.app-shell--collapsed .topbar-toggle {
  display: grid;
}

.topbar-toggle:hover {
  color: var(--text);
  border-color: var(--rule-strong);
}

.topbar-crumbs {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  font-size: var(--text-sm);
}

.topbar-workspace {
  color: var(--text-muted);
  white-space: nowrap;
}

.topbar-sep {
  color: var(--text-faint);
}

.topbar-title {
  color: var(--text);
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.cmd-trigger {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  height: 32px;
  padding: 0 11px;
  border: 1px solid var(--rule-strong);
  border-radius: var(--radius-pill);
  background: var(--bg-paper);
  color: var(--text-muted);
  font-size: var(--text-xs);
  cursor: pointer;
  box-shadow: var(--shadow-xs);
  transition:
    border-color var(--dur-1) var(--ease-soft),
    color var(--dur-1) var(--ease-soft),
    box-shadow var(--dur-2) var(--ease-out),
    transform var(--dur-1) var(--ease-spring);
}

.cmd-trigger:hover {
  border-color: var(--accent-border);
  color: var(--text);
  box-shadow: var(--shadow-sm);
}

.cmd-trigger:active {
  transform: scale(0.98);
}

.cmd-trigger__kbd {
  padding: 2px 6px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-pill);
  background: var(--bg-subtle);
  font-family: var(--font-mono);
  font-size: 10.5px;
  color: var(--text-muted);
}

.theme-toggle {
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  border: 1px solid var(--rule-strong);
  border-radius: var(--radius-pill);
  background: var(--bg-paper);
  color: var(--text-secondary);
  cursor: pointer;
  box-shadow: var(--shadow-xs);
  transition:
    border-color var(--dur-1) var(--ease-soft),
    color var(--dur-1) var(--ease-soft),
    transform var(--dur-2) var(--ease-spring),
    box-shadow var(--dur-1) var(--ease-soft);
}

.theme-toggle:hover {
  border-color: var(--accent-border);
  color: var(--accent);
  box-shadow: var(--shadow-sm);
}

.theme-toggle:active {
  transform: scale(0.92);
}

.theme-icon-enter-active,
.theme-icon-leave-active {
  transition:
    opacity 150ms var(--ease-soft),
    transform 200ms var(--ease-spring);
}

.theme-icon-enter-from {
  opacity: 0;
  transform: rotate(-35deg) scale(0.75);
}

.theme-icon-leave-to {
  opacity: 0;
  transform: rotate(35deg) scale(0.75);
}

.app-content {
  flex: 1;
  width: 100%;
  max-width: var(--content-max);
  margin: 0 auto;
  padding: var(--space-8) var(--gutter) var(--space-12);
}

.app-content--task {
  flex: 1 1 0;
  max-width: none;
  padding: 0;
  height: 100%;
  max-height: 100vh;
  min-height: 0;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}
</style>
