<script setup lang="ts">
import { computed } from 'vue'

import { projectStatusLabel, taskStatusLabel } from '@/utils/format'

type BadgeKind = 'project' | 'task' | 'file' | 'custom'

const props = withDefaults(
  defineProps<{
    status: string
    kind?: BadgeKind
    label?: string
    dot?: boolean
  }>(),
  { kind: 'custom', label: undefined, dot: true },
)

const tone = computed(() => {
  const status = props.status
  if (status === 'active') return 'active'
  if (status === 'completed' || status === 'parsed' || status === 'ready') return 'success'
  if (status === 'archived' || status === 'deleted') return 'muted'
  if (status === 'failed' || status === 'error') return 'danger'
  if (status === 'processing' || status === 'pending' || status === 'running') return 'warning'
  return 'neutral'
})

const isLive = computed(
  () =>
    props.status === 'processing' ||
    props.status === 'pending' ||
    props.status === 'running',
)

const text = computed(() => {
  if (props.label) return props.label
  if (props.kind === 'project') return projectStatusLabel(props.status)
  if (props.kind === 'task') return taskStatusLabel(props.status)
  return props.status
})
</script>

<template>
  <span class="status-badge" :data-tone="tone" :class="{ 'status-badge--live': isLive }">
    <span v-if="dot" class="status-badge__dot" aria-hidden="true" />
    {{ text }}
  </span>
</template>

<style scoped>
.status-badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 22px;
  padding: 0 9px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-pill);
  background: var(--bg-subtle);
  color: var(--text-secondary);
  font-size: var(--text-xs);
  font-weight: 500;
  line-height: 1;
  white-space: nowrap;
}

.status-badge__dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: currentColor;
  flex-shrink: 0;
}

.status-badge--live .status-badge__dot {
  animation: pulse-soft 1.4s ease-in-out infinite;
}

.status-badge[data-tone='active'] {
  color: var(--accent);
  border-color: var(--accent-border);
  background: var(--accent-soft);
}

.status-badge[data-tone='success'] {
  color: var(--success);
  border-color: var(--success-border);
  background: var(--success-soft);
}

.status-badge[data-tone='warning'] {
  color: var(--warning);
  border-color: var(--warning-border);
  background: var(--warning-soft);
}

.status-badge[data-tone='danger'] {
  color: var(--danger);
  border-color: var(--danger-border);
  background: var(--danger-soft);
}

.status-badge[data-tone='muted'] {
  color: var(--text-muted);
  border-color: var(--rule);
  background: var(--bg-subtle);
}

.status-badge[data-tone='neutral'] {
  color: var(--text-secondary);
}
</style>
