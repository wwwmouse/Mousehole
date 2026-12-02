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

const text = computed(() => {
  if (props.label) return props.label
  if (props.kind === 'project') return projectStatusLabel(props.status)
  if (props.kind === 'task') return taskStatusLabel(props.status)
  return props.status
})
</script>

<template>
  <span class="status-badge" :data-tone="tone">
    <span v-if="dot" class="status-badge__dot" aria-hidden="true" />
    {{ text }}
  </span>
</template>
<style scoped>
.status-badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 2px 9px;
  border: 1px solid var(--glass-border);
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.04);
  color: var(--text-secondary);
  font-family: var(--font-mono);
  font-size: 10.5px;
  letter-spacing: 0.08em;
  line-height: 18px;
  white-space: nowrap;
}

.status-badge__dot {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: currentColor;
  box-shadow: 0 0 8px 1px currentColor;
  opacity: 0.9;
}

.status-badge[data-tone='active'] {
  color: #a8c2ff;
  border-color: rgba(122, 162, 255, 0.34);
  background: rgba(122, 162, 255, 0.12);
}

.status-badge[data-tone='success'] {
  color: #86efac;
  border-color: rgba(74, 222, 128, 0.32);
  background: rgba(74, 222, 128, 0.1);
}

.status-badge[data-tone='warning'] {
  color: #fcd34d;
  border-color: rgba(251, 191, 36, 0.32);
  background: rgba(251, 191, 36, 0.1);
}

.status-badge[data-tone='danger'] {
  color: #fda4af;
  border-color: rgba(251, 113, 133, 0.32);
  background: rgba(251, 113, 133, 0.1);
}

.status-badge[data-tone='muted'] {
  color: var(--text-faint);
  border-color: rgba(255, 255, 255, 0.07);
  background: rgba(255, 255, 255, 0.025);
}

.status-badge[data-tone='neutral'] {
  color: var(--text-secondary);
}
</style>
