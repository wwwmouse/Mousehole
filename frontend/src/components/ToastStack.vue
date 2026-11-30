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
      <div v-for="toast in app.toasts" :key="toast.id" class="toast" :data-kind="toast.kind" role="status">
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
  right: 20px;
  bottom: 20px;
  z-index: var(--z-toast);
  display: flex;
  flex-direction: column;
  gap: 10px;
  width: min(390px, calc(100vw - 40px));
  pointer-events: none;
}

.toast {
  position: relative;
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 12px 12px 12px 14px;
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 12px;
  background: rgba(11, 14, 23, 0.96);
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.07),
    0 24px 60px -24px rgba(0, 0, 0, 1);
  overflow: hidden;
  pointer-events: auto;
}

.toast::before {
  content: '';
  position: absolute;
  left: 0;
  top: 0;
  bottom: 0;
  width: 2px;
  background: var(--accent);
  box-shadow: 0 0 14px 1px rgba(122, 162, 255, 0.7);
}

.toast[data-kind='success'] {
  border-color: rgba(74, 222, 128, 0.28);
}

.toast[data-kind='success']::before {
  background: var(--success);
  box-shadow: 0 0 14px 1px rgba(74, 222, 128, 0.6);
}

.toast[data-kind='error'] {
  border-color: rgba(251, 113, 133, 0.3);
}

.toast[data-kind='error']::before {
  background: var(--danger);
  box-shadow: 0 0 14px 1px rgba(251, 113, 133, 0.65);
}

.toast__icon {
  flex-shrink: 0;
  margin-top: 1px;
  color: var(--text-muted);
}

.toast[data-kind='success'] .toast__icon {
  color: var(--success);
}

.toast[data-kind='error'] .toast__icon {
  color: var(--danger);
}

.toast[data-kind='info'] .toast__icon {
  color: var(--accent);
}

.toast__body {
  flex: 1;
  min-width: 0;
}

.toast__message {
  margin: 0;
  font-size: 12.5px;
  line-height: 1.5;
  color: var(--text);
  overflow-wrap: anywhere;
}

.toast__detail {
  margin: 3px 0 0;
  font-family: var(--font-mono);
  font-size: 10.5px;
  letter-spacing: 0.02em;
  color: var(--text-faint);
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
  border-radius: 7px;
  background: transparent;
  color: var(--text-muted);
  cursor: pointer;
}

.toast__close:hover {
  background: rgba(255, 255, 255, 0.07);
  color: var(--text);
}

.toast-enter-active,
.toast-leave-active {
  transition:
    opacity var(--dur-2) var(--ease-soft),
    transform var(--dur-2) var(--ease-soft);
}

.toast-enter-from,
.toast-leave-to {
  opacity: 0;
  transform: translateY(8px) scale(0.98);
}

.toast-leave-active {
  position: absolute;
}

.toast-move {
  transition: transform var(--dur-2) var(--ease-soft);
}
</style>
