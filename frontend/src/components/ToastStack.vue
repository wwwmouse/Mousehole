<script setup lang="ts">
import AppIcon from '@/components/AppIcon.vue'
import { useAppStore } from '@/stores/app'

const app = useAppStore()

const icons: Record<string, string> = {
  success: 'check',
  error: 'alert',
  info: 'info',
}
</script>

<template>
  <div class="toast-stack" aria-live="polite" aria-atomic="false">
    <TransitionGroup name="toast">
      <div
        v-for="toast in app.toasts"
        :key="toast.id"
        class="toast"
        :data-kind="toast.kind"
        :role="toast.kind === 'error' ? 'alert' : 'status'"
      >
        <AppIcon class="toast__icon" :name="icons[toast.kind] ?? 'info'" :size="16" />
        <div class="toast__body">
          <p class="toast__message">{{ toast.message }}</p>
          <p v-if="toast.detail" class="toast__detail">{{ toast.detail }}</p>
        </div>
        <button type="button" class="toast__close" aria-label="关闭提示" @click="app.dismissToast(toast.id)">
          <AppIcon name="close" :size="14" />
        </button>
      </div>
    </TransitionGroup>
  </div>
</template>
<style scoped>
.toast-stack {
  position: fixed;
  right: 22px;
  bottom: 22px;
  z-index: var(--z-toast);
  display: flex;
  flex-direction: column;
  gap: 10px;
  width: min(390px, calc(100vw - 44px));
  pointer-events: none;
}

.toast {
  position: relative;
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 12px 12px 12px 15px;
  border: 1px solid var(--rule-strong);
  border-radius: var(--radius-lg);
  background: var(--bg-elevated);
  box-shadow: var(--shadow-lg), var(--surface-edge);
  overflow: hidden;
  pointer-events: auto;
}

.toast::before {
  content: '';
  position: absolute;
  left: 0;
  top: 0;
  bottom: 0;
  width: 3px;
  background: var(--accent);
}

.toast[data-kind='success'] {
  border-color: var(--success-border);
}

.toast[data-kind='success']::before {
  background: var(--success);
}

.toast[data-kind='error'] {
  border-color: var(--danger-border);
}

.toast[data-kind='error']::before {
  background: var(--danger);
}

.toast__icon {
  flex-shrink: 0;
  margin-top: 2px;
  color: var(--accent);
}

.toast[data-kind='success'] .toast__icon {
  color: var(--success);
}

.toast[data-kind='error'] .toast__icon {
  color: var(--danger);
}

.toast__body {
  flex: 1;
  min-width: 0;
}

.toast__message {
  margin: 0;
  font-size: var(--text-sm);
  font-weight: 500;
  line-height: 1.5;
  color: var(--text);
  overflow-wrap: anywhere;
}

.toast__detail {
  margin: 3px 0 0;
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  color: var(--text-muted);
  overflow-wrap: anywhere;
}

.toast__close {
  flex-shrink: 0;
  display: grid;
  place-items: center;
  width: 24px;
  height: 24px;
  padding: 0;
  border: 0;
  border-radius: var(--radius-xs);
  background: transparent;
  color: var(--text-muted);
  cursor: pointer;
}

.toast__close:hover {
  background: var(--bg-hover);
  color: var(--text);
}

.toast-enter-active {
  transition:
    opacity 200ms var(--ease-out),
    transform 260ms var(--ease-spring);
}

.toast-leave-active {
  transition:
    opacity 160ms var(--ease-soft),
    transform 180ms var(--ease-soft);
  position: absolute;
}

.toast-enter-from,
.toast-leave-to {
  opacity: 0;
  transform: translateY(10px) scale(0.96);
}

.toast-move {
  transition: transform 240ms var(--ease-out);
}
</style>
