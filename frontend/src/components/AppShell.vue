<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'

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

function isActive(item: NavItem): boolean {
  if (item.to === '/') return route.path === '/'
  return route.path.startsWith(item.to)
}

onMounted(() => {
  void app.loadWorkspace()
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
        <div class="workspace-chip" :title="workspaceTitle">
          <span class="workspace-chip__dot" :data-state="app.workspaceState" aria-hidden="true" />
          <div class="workspace-chip__body">
            <span class="workspace-chip__label">Active workspace</span>
            <span class="workspace-chip__name">{{ workspaceLabel }}</span>
          </div>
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
          <span class="topbar-version">v0.4.0</span>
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
  padding: 16px 14px 14px 16px;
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
  font-weight: 660;
  letter-spacing: -0.03em;
  line-height: 1.2;
  white-space: nowrap;
  color: var(--text);
}

.brand-sub {
  font-family: var(--font-mono);
  font-size: 9.5px;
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
  font-size: 9.5px;
  letter-spacing: 0.18em;
  text-transform: uppercase;
  color: var(--text-faint);
}

.sidebar-nav {
  display: flex;
  flex-direction: column;
  gap: 3px;
  padding: 0 10px 12px;
  flex: 1;
  overflow-y: auto;
}

.nav-item {
  position: relative;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 9px 10px;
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

.workspace-chip {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 9px 10px;
  border: 1px solid var(--glass-border);
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.03);
  min-width: 0;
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
  box-shadow: 0 0 10px 2px rgba(74, 222, 128, 0.5);
}

.workspace-chip__dot[data-state='error'] {
  background: var(--danger);
  box-shadow: 0 0 10px 2px rgba(251, 113, 133, 0.5);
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

.workspace-chip__body {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.workspace-chip__label {
  font-family: var(--font-mono);
  font-size: 9px;
  text-transform: uppercase;
  letter-spacing: 0.14em;
  color: var(--text-faint);
  line-height: 1.5;
}

.workspace-chip__name {
  font-size: 12px;
  color: var(--text-secondary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.app-shell--collapsed .sidebar-footer {
  padding: 8px;
}

.app-shell--collapsed .workspace-chip {
  justify-content: center;
  padding: 10px 0;
}

.app-shell--collapsed .workspace-chip__body {
  display: none;
}

/* -------------------------------- topbar --------------------------------- */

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
  font-size: 11px;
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
  font-size: 10px;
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
  font-size: 10px;
  letter-spacing: 0.12em;
  color: var(--text-faint);
}

/* ------------------------------- content --------------------------------- */

.app-content {
  flex: 1;
  width: 100%;
  max-width: var(--content-max);
  padding: 34px var(--gutter) 88px;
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
