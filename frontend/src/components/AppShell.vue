<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import AppIcon from '@/components/AppIcon.vue'
import { useAppStore } from '@/stores/app'

interface NavItem {
  label: string
  to: string
  icon: string
}

const navItems: NavItem[] = [
  { label: 'Home', to: '/', icon: 'home' },
  { label: 'All Tasks', to: '/tasks', icon: 'flag' },
  { label: 'Projects', to: '/projects', icon: 'folder' },
  { label: 'Library', to: '/library', icon: 'library' },
  { label: 'Skills', to: '/skills', icon: 'sparkles' },
  { label: 'Settings', to: '/settings', icon: 'settings' },
]

const app = useAppStore()
const route = useRoute()
const router = useRouter()

/* ---- workspace capsule -> panel fluid morph ----------------------------- */

const workspaceOpen = ref(false)
const workspacePanel = ref<HTMLElement | null>(null)
const workspacePanelHeight = ref(0)
let panelObserver: ResizeObserver | null = null

const workspaceStyle = computed(() => ({
  '--ws-panel-h': `${workspacePanelHeight.value}px`,
}))

function measurePanel(): void {
  if (workspacePanel.value) workspacePanelHeight.value = workspacePanel.value.offsetHeight
}

async function toggleWorkspacePanel(): Promise<void> {
  if (app.sidebarCollapsed) {
    app.toggleSidebar()
    await nextTick()
  }
  workspaceOpen.value = !workspaceOpen.value
  if (!workspaceOpen.value) return
  await nextTick()
  measurePanel()
}

function closeWorkspacePanel(): void {
  workspaceOpen.value = false
}

function onWorkspaceNavigate(): void {
  closeWorkspacePanel()
}

function onDocumentPointerDown(event: PointerEvent): void {
  if (!workspaceOpen.value) return
  const target = event.target as Node | null
  if (target && workspacePanel.value?.closest('.ws-morph')?.contains(target)) return
  closeWorkspacePanel()
}

function onDocumentKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape') closeWorkspacePanel()
}

watch(workspaceOpen, (open) => {
  if (open) {
    document.addEventListener('pointerdown', onDocumentPointerDown)
    document.addEventListener('keydown', onDocumentKeydown)
  } else {
    document.removeEventListener('pointerdown', onDocumentPointerDown)
    document.removeEventListener('keydown', onDocumentKeydown)
  }
})

watch(
  () => route.fullPath,
  () => closeWorkspacePanel(),
)

onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', onDocumentPointerDown)
  document.removeEventListener('keydown', onDocumentKeydown)
  panelObserver?.disconnect()
})

const pageTitle = computed(() => {
  const title = route.meta.title
  return typeof title === 'string' ? title : 'mousehole'
})

const workspaceLabel = computed(() => {
  if (app.workspaceState === 'loading') return '加载工作空间…'
  if (app.workspaceState === 'error') return '工作空间不可用'
  return app.currentWorkspace?.name ?? '未命名工作空间'
})

const workspaceTitle = computed(() => {
  if (app.workspaceState === 'error') return app.workspaceError ?? '工作空间不可用'
  return workspaceLabel.value
})

const workspaceLinks: NavItem[] = [
  { label: 'All Tasks', to: '/tasks', icon: 'flag' },
  { label: 'Projects', to: '/projects', icon: 'folder' },
  { label: 'Library', to: '/library', icon: 'library' },
]

const workspaceStateLabel = computed(() => {
  if (app.workspaceState === 'loading') return '连接中'
  if (app.workspaceState === 'error') return '不可用'
  return '本地就绪'
})

function isActive(item: NavItem): boolean {
  if (item.to === '/') return route.path === '/'
  return route.path.startsWith(item.to)
}

onMounted(() => {
  void app.loadWorkspace()
  if (workspacePanel.value && 'ResizeObserver' in window) {
    panelObserver = new ResizeObserver(measurePanel)
    panelObserver.observe(workspacePanel.value)
  }
  measurePanel()
})
</script>

<template>
  <div class="app-shell" :class="{ 'app-shell--collapsed': app.sidebarCollapsed }">
    <aside class="sidebar">
      <div class="sidebar-brand">
        <RouterLink to="/" class="brand-link" aria-label="mousehole 首页">
          <span class="brand-badge">
            <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
              <circle cx="12" cy="13.2" r="4" fill="none" stroke="currentColor" stroke-width="1.7" />
              <path
                d="M6.6 8.2c1.7-1.5 3.5-2.2 5.4-2.2s3.7.7 5.4 2.2"
                fill="none"
                stroke="currentColor"
                stroke-width="1.4"
                stroke-linecap="round"
                opacity="0.75"
              />
            </svg>
          </span>
          <span class="brand-copy">
            <span class="brand-name">mousehole</span>
            <span class="brand-sub">local ai workspace</span>
          </span>
        </RouterLink>
        <button
          type="button"
          class="sidebar-collapse"
          :aria-label="app.sidebarCollapsed ? '展开侧边栏' : '折叠侧边栏'"
          :title="app.sidebarCollapsed ? '展开侧边栏' : '折叠侧边栏'"
          @click="app.toggleSidebar()"
        >
          <AppIcon name="panel" :size="15" />
        </button>
      </div>

      <div class="sidebar-nav-label">Workspace</div>

      <nav class="sidebar-nav" aria-label="主导航">
        <RouterLink
          v-for="item in navItems"
          :key="item.to"
          :to="item.to"
          class="nav-item"
          :class="{ 'nav-item--active': isActive(item) }"
          :title="app.sidebarCollapsed ? item.label : undefined"
        >
          <span class="nav-item__icon"><AppIcon :name="item.icon" :size="17" /></span>
          <span class="nav-item__label">{{ item.label }}</span>
          <span class="nav-item__spark" aria-hidden="true" />
        </RouterLink>
      </nav>

      <div class="sidebar-footer">
        <div
          class="ws-morph"
          :class="{ 'ws-morph--open': workspaceOpen }"
          :style="workspaceStyle"
        >
          <div
            ref="workspacePanel"
            class="ws-panel"
            role="dialog"
            aria-label="Workspace 面板"
            :aria-hidden="!workspaceOpen"
          >
            <div class="ws-panel__head">
              <span class="ws-panel__eyebrow">Workspace</span>
              <span class="ws-panel__state" :data-state="app.workspaceState">
                <span class="ws-panel__state-dot" aria-hidden="true" />
                {{ workspaceStateLabel }}
              </span>
            </div>
            <p class="ws-panel__name">{{ workspaceLabel }}</p>
            <p class="ws-panel__meta">
              {{ app.currentWorkspace?.id ? 'LOCAL · 单用户' : '未连接工作空间' }}
            </p>

            <div class="ws-panel__rule" />

            <nav class="ws-panel__nav" aria-label="工作空间快捷入口">
              <RouterLink
                v-for="item in workspaceLinks"
                :key="item.to"
                :to="item.to"
                class="ws-panel__link"
                @click="onWorkspaceNavigate"
              >
                <AppIcon :name="item.icon" :size="14" />
                <span>{{ item.label }}</span>
                <AppIcon name="chevron-right" :size="11" class="ws-panel__chevron" />
              </RouterLink>
            </nav>

            <button
              type="button"
              class="ws-panel__open-settings"
              @click="router.push('/settings'); onWorkspaceNavigate()"
            >
              管理 Provider 与工作空间
              <AppIcon name="chevron-right" :size="12" />
            </button>
          </div>

          <button
            type="button"
            class="ws-chip"
            :aria-expanded="workspaceOpen"
            aria-haspopup="dialog"
            :title="workspaceTitle"
            @click="toggleWorkspacePanel"
          >
            <span
              class="workspace-chip__dot"
              :data-state="app.workspaceState"
              aria-hidden="true"
            />
            <span class="ws-chip__body">
              <span class="ws-chip__label">Active workspace</span>
              <span class="ws-chip__name">{{ workspaceLabel }}</span>
            </span>
            <span class="ws-chip__toggle" aria-hidden="true">
              <AppIcon name="plus" :size="13" />
            </span>
          </button>
        </div>
      </div>
    </aside>

    <div class="app-main">
      <header class="topbar">
        <div class="topbar-left">
          <button
            type="button"
            class="topbar-toggle"
            :aria-label="app.sidebarCollapsed ? '展开侧边栏' : '折叠侧边栏'"
            @click="app.toggleSidebar()"
          >
            <AppIcon name="panel" :size="15" />
          </button>
          <nav class="topbar-crumbs" aria-label="位置">
            <span class="topbar-workspace">{{ workspaceLabel }}</span>
            <span class="topbar-sep" aria-hidden="true">/</span>
            <span class="topbar-title">{{ pageTitle }}</span>
          </nav>
        </div>
        <div class="topbar-right">
          <span class="topbar-badge">
            <span class="topbar-badge__dot" aria-hidden="true" />
            LOCAL
          </span>
          <span class="topbar-version">v0.5.0</span>
        </div>
      </header>

      <main class="app-content" :class="{ 'app-content--task': route.name === 'task' }">
        <slot />
      </main>
    </div>
  </div>
</template>

<style scoped>
.app-shell {
  display: flex;
  min-height: 100vh;
  background: transparent;
}

/* ------------------------------- sidebar --------------------------------- */

.sidebar {
  position: sticky;
  top: 12px;
  display: flex;
  flex-direction: column;
  width: var(--sidebar-width);
  height: calc(100vh - 24px);
  margin: 12px 0 12px 12px;
  flex-shrink: 0;
  border: 1px solid var(--glass-border);
  border-radius: var(--radius-xl);
  background: var(--glass-bg);
  box-shadow: var(--glass-inner), var(--shadow-md);
  backdrop-filter: blur(22px) saturate(150%);
  -webkit-backdrop-filter: blur(22px) saturate(150%);
  overflow: hidden;
  transition: width var(--dur-2) var(--ease-soft);
  z-index: var(--z-sticky);
}

/* faint lime of light along the top edge of the panel */
.sidebar::before {
  content: '';
  position: absolute;
  inset: 0 0 auto;
  height: 1px;
  background: linear-gradient(
    90deg,
    transparent,
    rgba(122, 162, 255, 0.55),
    rgba(110, 231, 255, 0.35),
    transparent
  );
  opacity: 0.7;
}

.app-shell--collapsed .sidebar {
  width: var(--sidebar-collapsed-width);
}

.sidebar-brand {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 16px 16px 12px 16px;
  min-width: 0;
}

.brand-link {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
  overflow: hidden;
}

.brand-badge {
  position: relative;
  display: grid;
  place-items: center;
  width: 34px;
  height: 34px;
  flex-shrink: 0;
  border-radius: 11px;
  color: #dbe6ff;
  background:
    radial-gradient(120% 120% at 30% 15%, rgba(122, 162, 255, 0.45), transparent 62%),
    linear-gradient(160deg, rgba(255, 255, 255, 0.14), rgba(255, 255, 255, 0.02));
  border: 1px solid rgba(160, 190, 255, 0.34);
  box-shadow: 0 0 22px -6px rgba(79, 124, 255, 0.9), inset 0 1px 0 rgba(255, 255, 255, 0.28);
}

.brand-badge::after {
  content: '';
  position: absolute;
  inset: -1px;
  border-radius: inherit;
  background: conic-gradient(
    from 0deg,
    transparent 0deg,
    rgba(110, 231, 255, 0.5) 60deg,
    transparent 140deg,
    transparent 360deg
  );
  mask: linear-gradient(#000 0 0) content-box, linear-gradient(#000 0 0);
  -webkit-mask: linear-gradient(#000 0 0) content-box, linear-gradient(#000 0 0);
  mask-composite: exclude;
  -webkit-mask-composite: xor;
  padding: 1px;
  animation: badge-spin 9s linear infinite;
  opacity: 0.85;
}

@keyframes badge-spin {
  to {
    transform: rotate(360deg);
  }
}

.brand-copy {
  display: flex;
  flex-direction: column;
  gap: 0;
  min-width: 0;
}

.brand-name {
  font-family: var(--font-sans);
  font-size: 16px;
  font-weight: 600;
  letter-spacing: -0.02em;
  line-height: 1.2;
  white-space: nowrap;
  color: var(--text);
}

.brand-sub {
  font-family: var(--font-mono);
  font-size: 10.5px;
  letter-spacing: 0.16em;
  text-transform: uppercase;
  color: var(--text-faint);
  white-space: nowrap;
}

.sidebar-collapse {
  display: grid;
  place-items: center;
  width: 26px;
  height: 26px;
  padding: 0;
  border: 1px solid transparent;
  border-radius: var(--radius-xs);
  background: transparent;
  color: var(--text-muted);
  cursor: pointer;
  flex-shrink: 0;
  transition:
    background var(--dur-1) var(--ease-soft),
    color var(--dur-1) var(--ease-soft);
}

.sidebar-collapse:hover {
  background: var(--bg-hover);
  color: var(--text);
}

.app-shell--collapsed .sidebar-brand {
  justify-content: center;
  padding: 14px 8px;
}

.app-shell--collapsed .brand-copy,
.app-shell--collapsed .sidebar-collapse,
.app-shell--collapsed .sidebar-nav-label {
  display: none;
}

.sidebar-nav-label {
  padding: 2px 18px 8px;
  font-family: var(--font-mono);
  font-size: 10.5px;
  letter-spacing: 0.18em;
  text-transform: uppercase;
  color: var(--text-faint);
}

.sidebar-nav {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 0 12px 12px;
  flex: 1;
  min-height: 0;
  overflow-y: auto;
}

.nav-item {
  position: relative;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 12px;
  border: 1px solid transparent;
  border-radius: 10px;
  color: var(--text-secondary);
  font-size: 13px;
  letter-spacing: 0.01em;
  white-space: nowrap;
  transition:
    background var(--dur-2) var(--ease-soft),
    border-color var(--dur-2) var(--ease-soft),
    color var(--dur-2) var(--ease-soft),
    box-shadow var(--dur-2) var(--ease-soft);
}

.nav-item__icon {
  display: grid;
  place-items: center;
  flex-shrink: 0;
  color: var(--text-muted);
  transition: color var(--dur-2) var(--ease-soft);
}

.nav-item:hover {
  background: rgba(255, 255, 255, 0.05);
  color: var(--text);
}

.nav-item:hover .nav-item__icon {
  color: var(--aqua);
}

.nav-item__spark {
  position: absolute;
  right: 10px;
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: var(--aqua);
  box-shadow: 0 0 10px 2px rgba(34, 211, 238, 0.7);
  opacity: 0;
  transform: scale(0.6);
  transition:
    opacity var(--dur-2) var(--ease-soft),
    transform var(--dur-2) var(--ease-soft);
}

.nav-item--active {
  color: #fff;
  border-color: rgba(122, 162, 255, 0.3);
  background: linear-gradient(
    100deg,
    rgba(79, 124, 255, 0.26) 0%,
    rgba(34, 211, 238, 0.1) 100%
  );
  box-shadow:
    inset 2px 0 0 var(--accent),
    inset 0 1px 0 rgba(255, 255, 255, 0.12),
    0 8px 24px -14px rgba(79, 124, 255, 0.9);
}

.nav-item--active .nav-item__icon {
  color: var(--aqua);
}

.nav-item--active .nav-item__spark {
  opacity: 1;
  transform: scale(1);
}

.app-shell--collapsed .nav-item {
  justify-content: center;
  padding: 10px 0;
}

.app-shell--collapsed .nav-item__label,
.app-shell--collapsed .nav-item__spark {
  display: none;
}

/* ------------------------------- footer ---------------------------------- */

.sidebar-footer {
  padding: 10px;
  border-top: 1px solid rgba(255, 255, 255, 0.06);
}

/* capsule that morphs into a panel: height + radius share the fluid curve */
.ws-morph {
  --ease-fluid: cubic-bezier(0.22, 1, 0.36, 1);
  position: relative;
  display: flex;
  flex-direction: column;
  justify-content: flex-end;
  height: 46px;
  overflow: hidden;
  border: 1px solid rgba(255, 255, 255, 0.09);
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.035);
  transition:
    height 620ms var(--ease-fluid),
    border-radius 620ms var(--ease-fluid),
    background 420ms var(--ease-soft),
    border-color 420ms var(--ease-soft),
    box-shadow 520ms var(--ease-soft);
}

.ws-morph:hover {
  border-color: rgba(140, 175, 255, 0.28);
  background: rgba(122, 162, 255, 0.07);
}

.ws-morph--open {
  height: calc(46px + var(--ws-panel-h, 240px));
  border-color: rgba(140, 175, 255, 0.26);
  border-radius: 20px;
  background:
    linear-gradient(160deg, rgba(255, 255, 255, 0.07), rgba(255, 255, 255, 0.015)),
    rgba(9, 12, 20, 0.92);
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.1),
    0 24px 60px -30px rgba(0, 0, 0, 1),
    0 0 40px -24px rgba(79, 124, 255, 0.9);
}

.ws-chip {
  display: flex;
  align-items: center;
  gap: 9px;
  width: 100%;
  height: 46px;
  flex-shrink: 0;
  padding: 0 12px;
  border: 0;
  background: transparent;
  color: inherit;
  text-align: left;
  cursor: pointer;
}

.workspace-chip__dot {
  width: 7px;
  height: 7px;
  flex-shrink: 0;
  border-radius: 50%;
  background: var(--text-faint);
  transition: background var(--dur-2) linear;
}

.workspace-chip__dot[data-state='ready'] {
  background: var(--success);
  box-shadow: 0 0 10px 2px rgba(74, 222, 128, 0.55);
}

.workspace-chip__dot[data-state='error'] {
  background: var(--danger);
  box-shadow: 0 0 10px 2px rgba(251, 113, 133, 0.55);
}

.workspace-chip__dot[data-state='loading'] {
  background: var(--warning);
  animation: dot-pulse 1.4s ease-in-out infinite;
}

@keyframes dot-pulse {
  50% {
    opacity: 0.35;
  }
}

.ws-chip__body {
  display: flex;
  flex-direction: column;
  min-width: 0;
  flex: 1;
}

.ws-chip__label {
  font-family: var(--font-mono);
  font-size: 10.5px;
  text-transform: uppercase;
  letter-spacing: 0.16em;
  color: var(--text-faint);
  line-height: 1.5;
}

.ws-chip__name {
  font-size: 12px;
  color: var(--text-secondary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  line-height: 1.4;
}

.ws-chip__toggle {
  display: grid;
  place-items: center;
  width: 22px;
  height: 22px;
  flex-shrink: 0;
  border: 1px solid rgba(255, 255, 255, 0.09);
  border-radius: 50%;
  color: var(--text-muted);
  transition:
    transform 520ms var(--ease-fluid),
    color var(--dur-2) var(--ease-soft),
    border-color var(--dur-2) var(--ease-soft);
}

.ws-morph:hover .ws-chip__toggle {
  border-color: rgba(140, 175, 255, 0.4);
  color: var(--text);
}

.ws-morph--open .ws-chip__toggle {
  transform: rotate(45deg);
  border-color: rgba(140, 175, 255, 0.5);
  color: var(--aqua);
}

/* panel content lives under the capsule and is clipped while collapsed */
.ws-panel {
  flex-shrink: 0;
  padding: 6px 12px 10px;
  opacity: 0;
  transform: translateY(10px);
  transition:
    opacity 260ms var(--ease-soft) 60ms,
    transform 420ms var(--ease-fluid) 40ms;
}

.ws-morph--open .ws-panel {
  opacity: 1;
  transform: none;
}

.ws-panel__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding-top: 4px;
}

.ws-panel__eyebrow {
  font-family: var(--font-mono);
  font-size: 10.5px;
  letter-spacing: 0.18em;
  text-transform: uppercase;
  color: var(--text-faint);
}

.ws-panel__state {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-family: var(--font-mono);
  font-size: 10.5px;
  letter-spacing: 0.08em;
  color: var(--text-muted);
}

.ws-panel__state-dot {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: var(--text-faint);
}

.ws-panel__state[data-state='ready'] .ws-panel__state-dot {
  background: var(--success);
  box-shadow: 0 0 8px 1px rgba(74, 222, 128, 0.6);
}

.ws-panel__state[data-state='error'] .ws-panel__state-dot {
  background: var(--danger);
}

.ws-panel__state[data-state='loading'] .ws-panel__state-dot {
  background: var(--warning);
}

.ws-panel__name {
  margin: 8px 0 2px;
  font-size: 15px;
  font-weight: 600;
  letter-spacing: -0.015em;
  color: var(--text);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.ws-panel__meta {
  margin: 0;
  font-family: var(--font-mono);
  font-size: 10.5px;
  letter-spacing: 0.1em;
  text-transform: uppercase;
  color: var(--text-faint);
}

.ws-panel__rule {
  height: 1px;
  margin: 12px 0 10px;
  background: linear-gradient(90deg, rgba(255, 255, 255, 0.12), transparent);
}

.ws-panel__nav {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.ws-panel__link {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 7px 8px;
  border-radius: 8px;
  font-size: 12px;
  color: var(--text-secondary);
  transition:
    background var(--dur-1) var(--ease-soft),
    color var(--dur-1) var(--ease-soft);
}

.ws-panel__link svg {
  color: var(--text-muted);
}

.ws-panel__link:hover {
  background: rgba(122, 162, 255, 0.12);
  color: var(--text);
}

.ws-panel__link:hover svg {
  color: var(--aqua);
}

.ws-panel__chevron {
  margin-left: auto;
  opacity: 0.45;
}

.ws-panel__open-settings {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  width: 100%;
  margin-top: 10px;
  padding: 8px 9px;
  border: 1px solid rgba(122, 162, 255, 0.22);
  border-radius: 9px;
  background: rgba(122, 162, 255, 0.09);
  color: #cfe0ff;
  font-size: 12px;
  cursor: pointer;
  transition:
    background var(--dur-1) var(--ease-soft),
    border-color var(--dur-1) var(--ease-soft);
}

.ws-panel__open-settings:hover {
  border-color: rgba(122, 162, 255, 0.45);
  background: rgba(122, 162, 255, 0.16);
}

.app-shell--collapsed .sidebar-footer {
  padding: 8px;
}

.app-shell--collapsed .ws-morph {
  border-radius: 999px;
}

.app-shell--collapsed .ws-chip {
  justify-content: center;
  padding: 0;
}

.app-shell--collapsed .ws-chip__body,
.app-shell--collapsed .ws-chip__toggle,
.app-shell--collapsed .ws-panel {
  display: none;
}

@media (prefers-reduced-motion: reduce) {
  .ws-morph {
    transition: none;
  }

  .ws-panel,
  .ws-chip__toggle {
    transition: none;
  }
}


.app-main {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
}

.topbar {
  position: sticky;
  top: 0;
  z-index: var(--z-topbar);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  height: var(--topbar-height);
  padding: 0 var(--gutter);
  border-bottom: 1px solid rgba(255, 255, 255, 0.06);
  background: linear-gradient(180deg, rgba(5, 6, 11, 0.76), rgba(5, 6, 11, 0.42));
  backdrop-filter: blur(18px) saturate(150%);
  -webkit-backdrop-filter: blur(18px) saturate(150%);
}

.topbar::after {
  content: '';
  position: absolute;
  left: 0;
  right: 0;
  bottom: -1px;
  height: 1px;
  background: linear-gradient(
    90deg,
    transparent,
    rgba(122, 162, 255, 0.34),
    rgba(110, 231, 255, 0.2),
    transparent
  );
}

.topbar-left {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
}

.topbar-toggle {
  display: none;
  place-items: center;
  width: 30px;
  height: 30px;
  padding: 0;
  border: 1px solid var(--glass-border);
  border-radius: var(--radius-xs);
  background: rgba(255, 255, 255, 0.04);
  color: var(--text-muted);
  cursor: pointer;
}

.topbar-toggle:hover {
  color: var(--text);
}

.topbar-crumbs {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  font-family: var(--font-mono);
  font-size: 12px;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}

.topbar-workspace {
  color: var(--text-muted);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 220px;
}

.topbar-sep {
  color: var(--text-faint);
}

.topbar-title {
  color: var(--text);
  font-weight: 600;
  white-space: nowrap;
}

.topbar-right {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.topbar-badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 24px;
  padding: 0 10px;
  border: 1px solid rgba(74, 222, 128, 0.28);
  border-radius: 999px;
  background: rgba(74, 222, 128, 0.08);
  font-family: var(--font-mono);
  font-size: 10.5px;
  letter-spacing: 0.14em;
  color: #a7f3c4;
}

.topbar-badge__dot {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: var(--success);
  box-shadow: 0 0 8px 2px rgba(74, 222, 128, 0.6);
}

.topbar-version {
  font-family: var(--font-mono);
  font-size: 10.5px;
  letter-spacing: 0.12em;
  color: var(--text-faint);
}

/* ------------------------------- content --------------------------------- */

.app-content {
  flex: 1;
  width: 100%;
  max-width: var(--content-max);
  padding: 32px var(--gutter) 96px;
  margin: 0 auto;
}

.app-content--task {
  max-width: none;
  padding: 24px 24px 64px 16px;
}

.app-shell--collapsed .topbar-toggle {
  display: grid;
}

@media (max-width: 1100px) {
  :root {
    --gutter: 24px;
  }
}

@media (max-width: 900px) {
  .app-content {
    padding: 24px 18px 56px;
  }

  .topbar {
    padding: 0 18px;
  }

  .sidebar {
    width: var(--sidebar-collapsed-width);
  }

  .brand-copy,
  .sidebar-nav-label,
  .nav-item__label,
  .workspace-chip__body {
    display: none;
  }
}
</style>
