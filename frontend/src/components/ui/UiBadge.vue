<script setup lang="ts">
withDefaults(
  defineProps<{
    tone?: 'neutral' | 'accent' | 'success' | 'warning' | 'danger' | 'violet' | 'teal'
    dot?: boolean
    mono?: boolean
  }>(),
  {
    tone: 'neutral',
    dot: false,
    mono: false,
  },
)
</script>

<template>
  <span
    class="ui-badge"
    :class="[`ui-badge--${tone}`, { 'ui-badge--mono': mono }]"
  >
    <span v-if="dot" class="ui-badge__dot" aria-hidden="true" />
    <slot />
  </span>
</template>

<style scoped>
.ui-badge {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 22px;
  padding: 0 8px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-pill);
  background: var(--bg-subtle);
  color: var(--text-secondary);
  font-size: var(--text-xs);
  font-weight: 500;
  line-height: 1;
  white-space: nowrap;
}

.ui-badge--mono {
  font-family: var(--font-mono);
  font-variant-numeric: tabular-nums;
  font-size: 11.5px;
}

.ui-badge__dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: currentColor;
  flex-shrink: 0;
}

.ui-badge--neutral {
  border-color: var(--rule);
  background: var(--bg-subtle);
  color: var(--text-muted);
}

.ui-badge--accent {
  border-color: var(--accent-border);
  background: var(--accent-soft);
  color: var(--accent);
}

.ui-badge--success {
  border-color: var(--success-border);
  background: var(--success-soft);
  color: var(--success);
}

.ui-badge--warning {
  border-color: var(--warning-border);
  background: var(--warning-soft);
  color: var(--warning);
}

.ui-badge--danger {
  border-color: var(--danger-border);
  background: var(--danger-soft);
  color: var(--danger);
}

.ui-badge--violet {
  border-color: var(--tone-violet-border);
  background: var(--tone-violet-soft);
  color: var(--tone-violet);
}

.ui-badge--teal {
  border-color: var(--tone-teal-border);
  background: var(--tone-teal-soft);
  color: var(--tone-teal);
}
</style>
