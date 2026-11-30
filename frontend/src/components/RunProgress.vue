<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, watch } from 'vue'

import AppIcon from '@/components/AppIcon.vue'
import { getExecution, listExecutions } from '@/api/endpoints'
import {
  executionStatusLabel,
  useExecutionProgress,
} from '@/composables/useExecutionProgress'
import { formatDateTime } from '@/utils/format'

const props = defineProps<{ taskId: string; refreshKey?: number }>()

const {
  detail,
  executions,
  expanded,
  progress,
  load,
  select,
  stopPolling,
} = useExecutionProgress(
  { listExecutions, getExecution },
  { taskId: () => props.taskId },
)

const statusLabel = computed(() =>
  detail.value ? executionStatusLabel(detail.value.status) : '',
)

watch(
  () => props.refreshKey,
  () => {
    void load()
  },
)
watch(
  () => props.taskId,
  () => {
    void load()
  },
)

onMounted(() => {
  void load()
})

onBeforeUnmount(stopPolling)
</script>

<template>
  <section v-if="detail" class="run-progress">
    <button
      type="button"
      class="run-progress__head"
      :aria-expanded="expanded"
      data-glow
      @click="expanded = !expanded"
    >
      <span
        class="run-progress__dot"
        :class="`run-progress__dot--${detail.status}`"
        aria-hidden="true"
      />
      <span class="run-progress__title">工作进度</span>
      <span v-if="detail.skill_name" class="run-progress__skill">{{ detail.skill_name }}</span>
      <span class="chip" :class="`chip--status-${detail.status}`">{{ statusLabel }}</span>
      <span class="run-progress__time">{{ formatDateTime(detail.created_at) }}</span>
      <AppIcon
        class="run-progress__chevron"
        :class="{ 'run-progress__chevron--open': expanded }"
        name="chevron-down"
        :size="13"
      />
    </button>

    <div v-if="expanded" class="run-progress__body">
      <ul
        v-if="detail.steps.length"
        class="run-progress__steps"
        :aria-label="`阶段进度 ${progress.completed}/${progress.total} 步`"
      >
        <li
          v-for="step in detail.steps"
          :key="step.id"
          class="run-progress__step"
          :class="`run-progress__step--${step.status}`"
        >
          <span class="run-progress__step-dot" aria-hidden="true" />
          <span>{{ step.name }}</span>
          <span class="run-progress__step-status">{{ step.status }}</span>
        </li>
      </ul>
      <details v-if="executions.length > 1" class="run-progress__history">
        <summary class="run-progress__history-summary">
          历史运行（{{ executions.length }}）
        </summary>
        <ul class="run-progress__history-list">
          <li v-for="item in executions" :key="item.id">
            <button
              type="button"
              class="run-progress__history-row"
              :class="{ 'run-progress__history-row--active': detail?.id === item.id }"
              data-glow
              @click="select(item)"
            >
              <span class="run-progress__dot" :class="`run-progress__dot--${item.status}`" />
              <span class="run-progress__history-status">
                {{ executionStatusLabel(item.status) }}
              </span>
              <span v-if="item.skill_name" class="run-progress__history-skill">{{ item.skill_name }}</span>
              <span class="run-progress__history-time">{{ formatDateTime(item.created_at) }}</span>
            </button>
          </li>
        </ul>
      </details>
      <ul v-if="detail.snapshots.length" class="run-progress__files">
        <li v-for="snapshot in detail.snapshots" :key="snapshot.id" class="run-progress__file">
          <AppIcon name="file" :size="11" />
          <span class="run-progress__file-name">{{ snapshot.filename_snapshot }}</span>
          <span class="chip chip--muted">
            {{ snapshot.usage_mode === 'direct' ? '直接使用' : '已摘要' }}
          </span>
        </li>
      </ul>
      <p class="run-progress__meta">
        <template v-if="detail.model_name">{{ detail.model_provider }} / {{ detail.model_name }}</template>
        <template v-if="detail.usage?.total_tokens"> · {{ detail.usage.total_tokens }} tokens</template>
        <template v-if="detail.snapshots.length">
          · 使用 {{ detail.snapshots.length }} 个文件（直接
          {{ detail.snapshots.filter((item) => item.usage_mode === 'direct').length }} / 摘要
          {{ detail.snapshots.filter((item) => item.usage_mode === 'summarized').length }}）
        </template>
      </p>
      <p v-if="detail.error_message" class="run-progress__error">{{ detail.error_message }}</p>
    </div>
  </section>
</template>
<style scoped>
/* RunProgress — Aurora Glass
   Collapsed: a single compact status line. Expanded: dark inset panel with
   glowing step dots, gradient progress rail and history rows. */

.run-progress {
  position: relative;
  border: 1px solid var(--glass-border);
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.028);
  overflow: hidden;
  transition:
    border-color var(--dur-2) var(--ease-soft),
    background var(--dur-2) var(--ease-soft);
}

.run-progress:hover {
  border-color: rgba(255, 255, 255, 0.12);
  background: rgba(255, 255, 255, 0.04);
}

.run-progress__head {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 8px 11px;
  border: 0;
  background: transparent;
  color: var(--text-muted);
  text-align: left;
  cursor: pointer;
  transition: background var(--dur-1) var(--ease-soft);
}

.run-progress__head:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: -2px;
  border-radius: 11px;
}

.run-progress__dot {
  width: 6px;
  height: 6px;
  flex-shrink: 0;
  border-radius: 50%;
  background: var(--text-faint);
  box-shadow: 0 0 0 3px rgba(255, 255, 255, 0.03);
  transition: background var(--dur-2) var(--ease-soft);
}

.run-progress__dot--running {
  background: var(--aqua);
  box-shadow:
    0 0 0 3px rgba(34, 211, 238, 0.12),
    0 0 12px 1px rgba(34, 211, 238, 0.85);
  animation: rp-pulse 1.8s var(--ease-soft) infinite;
}

.run-progress__dot--pending {
  background: var(--warning);
  box-shadow:
    0 0 0 3px rgba(251, 191, 36, 0.1),
    0 0 10px 1px rgba(251, 191, 36, 0.55);
}

.run-progress__dot--completed {
  background: var(--success);
  box-shadow:
    0 0 0 3px rgba(74, 222, 128, 0.1),
    0 0 10px 1px rgba(74, 222, 128, 0.5);
}

.run-progress__dot--failed {
  background: var(--danger);
  box-shadow:
    0 0 0 3px rgba(251, 113, 133, 0.1),
    0 0 10px 1px rgba(251, 113, 133, 0.6);
}

.run-progress__dot--cancelled {
  background: var(--warning);
  box-shadow: 0 0 0 3px rgba(251, 191, 36, 0.08);
}

.run-progress__title {
  font-family: var(--font-mono);
  font-size: 9.5px;
  font-weight: 500;
  letter-spacing: 0.16em;
  text-transform: uppercase;
  color: var(--text-muted);
}

.run-progress__skill {
  padding: 1px 8px;
  border: 1px solid rgba(122, 162, 255, 0.22);
  border-radius: 999px;
  background: rgba(122, 162, 255, 0.09);
  color: var(--accent-hover);
  font-size: 10.5px;
  line-height: 1.5;
  white-space: nowrap;
}

/* status chip in the summary line */
.run-progress__head .chip {
  height: 19px;
  padding: 0 8px;
  font-family: var(--font-mono);
  font-size: 8.5px;
  font-weight: 500;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}

.run-progress .chip--status-running {
  border-color: rgba(110, 231, 255, 0.32);
  background: rgba(34, 211, 238, 0.1);
  color: var(--aqua);
}

.run-progress .chip--status-pending {
  border-color: rgba(251, 191, 36, 0.3);
  background: var(--warning-soft);
  color: var(--warning);
}

.run-progress .chip--status-completed {
  border-color: rgba(74, 222, 128, 0.28);
  background: var(--success-soft);
  color: var(--success);
}

.run-progress .chip--status-failed {
  border-color: rgba(251, 113, 133, 0.32);
  background: var(--danger-soft);
  color: var(--danger);
}

.run-progress .chip--status-cancelled {
  border-color: rgba(251, 191, 36, 0.26);
  background: var(--warning-soft);
  color: var(--warning);
}

.run-progress__time {
  margin-left: auto;
  font-family: var(--font-mono);
  font-size: 9px;
  letter-spacing: 0.06em;
  color: var(--text-faint);
  white-space: nowrap;
}

.run-progress__chevron {
  flex-shrink: 0;
  color: var(--text-faint);
  transition:
    transform var(--dur-2) var(--ease-soft),
    color var(--dur-1) var(--ease-soft);
}

.run-progress__head:hover .run-progress__chevron {
  color: var(--text-secondary);
}

.run-progress__chevron--open {
  transform: rotate(180deg);
  color: var(--accent);
}

/* ------------------------------- expanded -------------------------------- */

.run-progress__body {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin: 0 8px 8px;
  padding: 13px 12px 11px;
  border: 1px solid rgba(255, 255, 255, 0.065);
  border-radius: 10px;
  background: rgba(0, 0, 0, 0.26);
  animation: rp-open 240ms var(--ease-out) both;
}

/* gradient progress rail along the top of the expanded panel */
.run-progress__body::before {
  content: '';
  position: absolute;
  inset: 0 10px auto;
  height: 2px;
  border-radius: 0 0 2px 2px;
  background: linear-gradient(90deg, var(--aqua) 0%, var(--accent) 52%, var(--violet) 100%);
  box-shadow: 0 0 20px -2px rgba(34, 211, 238, 0.8);
  pointer-events: none;
}

.run-progress__steps {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 1px;
}

.run-progress__step {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 4px 2px;
  font-size: 12px;
  color: var(--text-secondary);
  transition: color var(--dur-1) var(--ease-soft);
}

.run-progress__step-dot {
  width: 6px;
  height: 6px;
  flex-shrink: 0;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.18);
  box-shadow: 0 0 0 3px rgba(255, 255, 255, 0.02);
  transition:
    background var(--dur-2) var(--ease-soft),
    box-shadow var(--dur-2) var(--ease-soft);
}

.run-progress__step--completed .run-progress__step-dot {
  background: var(--success);
  box-shadow:
    0 0 0 3px rgba(74, 222, 128, 0.1),
    0 0 10px 1px rgba(74, 222, 128, 0.55);
}

.run-progress__step--running .run-progress__step-dot {
  background: var(--aqua);
  box-shadow:
    0 0 0 3px rgba(34, 211, 238, 0.14),
    0 0 13px 1px rgba(34, 211, 238, 0.9);
  animation: rp-pulse 1.6s var(--ease-soft) infinite;
}

.run-progress__step--pending .run-progress__step-dot {
  background: rgba(255, 255, 255, 0.18);
}

.run-progress__step--failed .run-progress__step-dot {
  background: var(--danger);
  box-shadow:
    0 0 0 3px rgba(251, 113, 133, 0.1),
    0 0 10px 1px rgba(251, 113, 133, 0.6);
}

.run-progress__step--running {
  color: var(--text);
}

.run-progress__step-status {
  margin-left: auto;
  font-family: var(--font-mono);
  font-size: 8.5px;
  letter-spacing: 0.12em;
  text-transform: uppercase;
  color: var(--text-faint);
}

.run-progress__step--running .run-progress__step-status {
  color: var(--aqua);
}

.run-progress__step--completed .run-progress__step-status {
  color: var(--success);
}

.run-progress__step--failed .run-progress__step-status {
  color: var(--danger);
}

/* -------------------------------- history -------------------------------- */

.run-progress__history {
  margin: 0;
  padding-top: 9px;
  border-top: 1px solid rgba(255, 255, 255, 0.06);
}

.run-progress__history-summary {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 2px 2px 2px 0;
  font-family: var(--font-mono);
  font-size: 9px;
  letter-spacing: 0.14em;
  text-transform: uppercase;
  color: var(--text-faint);
  cursor: pointer;
  list-style: none;
  user-select: none;
  transition: color var(--dur-1) var(--ease-soft);
}

.run-progress__history-summary::-webkit-details-marker {
  display: none;
}

.run-progress__history-summary:hover {
  color: var(--aqua);
}

.run-progress__history-list {
  list-style: none;
  margin: 6px 0 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.run-progress__history-row {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 6px 8px;
  border: 1px solid transparent;
  border-radius: 8px;
  background: transparent;
  color: var(--text-secondary);
  font-size: 11.5px;
  text-align: left;
  cursor: pointer;
  transition:
    background var(--dur-1) var(--ease-soft),
    border-color var(--dur-1) var(--ease-soft),
    color var(--dur-1) var(--ease-soft);
}

.run-progress__history-row:hover {
  border-color: rgba(255, 255, 255, 0.07);
  background: rgba(255, 255, 255, 0.035);
  color: var(--text);
}

.run-progress__history-row--active {
  border-color: rgba(122, 162, 255, 0.3);
  background: linear-gradient(100deg, rgba(79, 124, 255, 0.24), rgba(34, 211, 238, 0.08));
  color: var(--text);
  box-shadow: inset 2px 0 0 var(--accent);
}

.run-progress__history-row:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 1px;
}

.run-progress__history-status {
  min-width: 46px;
  font-family: var(--font-mono);
  font-size: 9px;
  letter-spacing: 0.1em;
  text-transform: uppercase;
  color: var(--text-muted);
}

.run-progress__history-row--active .run-progress__history-status {
  color: var(--accent-hover);
}

.run-progress__history-skill {
  font-size: 11px;
  color: var(--text-secondary);
}

.run-progress__history-time {
  margin-left: auto;
  font-family: var(--font-mono);
  font-size: 9px;
  letter-spacing: 0.04em;
  color: var(--text-faint);
  white-space: nowrap;
}

/* --------------------------------- files --------------------------------- */

.run-progress__files {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 1px;
}

.run-progress__file {
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 3px 2px;
  font-size: 11.5px;
  color: var(--text-secondary);
}

.run-progress__file svg {
  flex-shrink: 0;
  color: var(--text-faint);
}

.run-progress__file .chip {
  height: 17px;
  padding: 0 7px;
  font-family: var(--font-mono);
  font-size: 8.5px;
  letter-spacing: 0.06em;
  color: var(--text-muted);
}

.run-progress__file-name {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-family: var(--font-mono);
  font-size: 10.5px;
  letter-spacing: -0.01em;
  color: var(--text-muted);
}

.run-progress__meta {
  margin: 0;
  font-family: var(--font-mono);
  font-size: 9.5px;
  line-height: 1.6;
  letter-spacing: 0.03em;
  color: var(--text-faint);
}

.run-progress__error {
  margin: 0;
  padding: 7px 10px;
  border: 1px solid rgba(251, 113, 133, 0.3);
  border-radius: 8px;
  background: var(--danger-soft);
  color: var(--danger);
  font-size: 11px;
  line-height: 1.55;
  overflow-wrap: anywhere;
}

@keyframes rp-pulse {
  0%,
  100% {
    opacity: 1;
  }
  50% {
    opacity: 0.55;
  }
}

@keyframes rp-open {
  from {
    opacity: 0;
    transform: translateY(-4px);
  }
}

@media (prefers-reduced-motion: reduce) {
  .run-progress__dot--running,
  .run-progress__step--running .run-progress__step-dot,
  .run-progress__body {
    animation: none;
  }

  .run-progress__chevron {
    transition: none;
  }
}
</style>
