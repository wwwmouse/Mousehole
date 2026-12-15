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
          <span class="run-progress__step-status">{{ executionStatusLabel(step.status) }}</span>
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
.run-progress {
  position: relative;
  max-width: 780px;
  width: 100%;
  margin: 0 auto;
  border: 1px solid var(--rule);
  border-radius: var(--radius);
  background: var(--bg-paper);
  overflow: hidden;
  transition: border-color var(--dur-1) var(--ease-soft);
}

.run-progress:hover {
  border-color: var(--rule-strong);
}

.run-progress__head {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 8px 12px;
  border: 0;
  background: transparent;
  color: var(--text-secondary);
  text-align: left;
  cursor: pointer;
}

.run-progress__dot {
  width: 7px;
  height: 7px;
  flex-shrink: 0;
  border-radius: 50%;
  background: var(--text-faint);
}

.run-progress__dot--running {
  background: var(--accent);
  animation: pulse-soft 1.4s ease-in-out infinite;
}

.run-progress__dot--pending,
.run-progress__dot--cancelled {
  background: var(--warning);
}

.run-progress__dot--completed {
  background: var(--success);
}

.run-progress__dot--failed {
  background: var(--danger);
}

.run-progress__title {
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--text);
}

.run-progress__skill {
  padding: 2px 8px;
  border: 1px solid var(--tone-violet-border);
  border-radius: var(--radius-pill);
  background: var(--tone-violet-soft);
  color: var(--tone-violet);
  font-size: 11px;
  white-space: nowrap;
}

.run-progress__head .chip {
  height: 20px;
  padding: 0 8px;
  font-size: 11px;
}

.run-progress .chip--status-running {
  border-color: var(--accent-border);
  background: var(--accent-soft);
  color: var(--accent);
}

.run-progress .chip--status-pending,
.run-progress .chip--status-cancelled {
  border-color: var(--warning-border);
  background: var(--warning-soft);
  color: var(--warning);
}

.run-progress .chip--status-completed {
  border-color: var(--success-border);
  background: var(--success-soft);
  color: var(--success);
}

.run-progress .chip--status-failed {
  border-color: var(--danger-border);
  background: var(--danger-soft);
  color: var(--danger);
}

.run-progress__time {
  margin-left: auto;
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--text-faint);
  white-space: nowrap;
}

.run-progress__chevron {
  flex-shrink: 0;
  color: var(--text-muted);
  transition: transform var(--dur-2) var(--ease-soft);
}

.run-progress__chevron--open {
  transform: rotate(180deg);
  color: var(--accent);
}

.run-progress__body {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin: 0 10px 10px;
  padding: 12px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--bg-subtle);
}

.run-progress__steps {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.run-progress__step {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 3px 2px;
  font-size: var(--text-xs);
  color: var(--text-secondary);
}

.run-progress__step-dot {
  width: 6px;
  height: 6px;
  flex-shrink: 0;
  border-radius: 50%;
  background: var(--rule-hi);
}

.run-progress__step--completed .run-progress__step-dot {
  background: var(--success);
}

.run-progress__step--running .run-progress__step-dot {
  background: var(--accent);
  animation: pulse-soft 1.4s ease-in-out infinite;
}

.run-progress__step--failed .run-progress__step-dot {
  background: var(--danger);
}

.run-progress__step--running {
  color: var(--text);
  font-weight: 500;
}

.run-progress__step-status {
  margin-left: auto;
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--text-faint);
}

.run-progress__step--running .run-progress__step-status {
  color: var(--accent);
}

.run-progress__step--completed .run-progress__step-status {
  color: var(--success);
}

.run-progress__step--failed .run-progress__step-status {
  color: var(--danger);
}

.run-progress__history {
  margin: 0;
  padding-top: 8px;
  border-top: 1px solid var(--rule);
}

.run-progress__history-summary {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: var(--text-xs);
  color: var(--text-muted);
  cursor: pointer;
  list-style: none;
}

.run-progress__history-summary::-webkit-details-marker {
  display: none;
}

.run-progress__history-summary:hover {
  color: var(--accent);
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
  border-radius: var(--radius-xs);
  background: transparent;
  color: var(--text-secondary);
  font-size: var(--text-xs);
  text-align: left;
  cursor: pointer;
}

.run-progress__history-row:hover {
  background: var(--bg-hover);
  color: var(--text);
}

.run-progress__history-row--active {
  border-color: var(--accent-border);
  background: var(--accent-soft);
  color: var(--text);
}

.run-progress__history-status {
  min-width: 46px;
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--text-muted);
}

.run-progress__history-row--active .run-progress__history-status {
  color: var(--accent);
}

.run-progress__history-skill {
  font-size: var(--text-xs);
  color: var(--text-secondary);
}

.run-progress__history-time {
  margin-left: auto;
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--text-faint);
  white-space: nowrap;
}

.run-progress__files {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.run-progress__file {
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: var(--text-xs);
  color: var(--text-secondary);
}

.run-progress__file svg {
  flex-shrink: 0;
  color: var(--text-muted);
}

.run-progress__file-name {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-family: var(--font-mono);
  font-size: 11.5px;
  color: var(--text-secondary);
}

.run-progress__meta {
  margin: 0;
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--text-faint);
}

.run-progress__error {
  margin: 0;
  padding: 8px 10px;
  border: 1px solid var(--danger-border);
  border-radius: var(--radius-xs);
  background: var(--danger-soft);
  color: var(--danger);
  font-size: var(--text-xs);
  line-height: 1.55;
  overflow-wrap: anywhere;
}
</style>
