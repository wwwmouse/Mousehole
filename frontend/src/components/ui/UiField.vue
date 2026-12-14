<script setup lang="ts">
withDefaults(
  defineProps<{
    label?: string
    forId?: string
    hint?: string
    error?: string | null
    required?: boolean
  }>(),
  {
    label: undefined,
    forId: undefined,
    hint: undefined,
    error: null,
    required: false,
  },
)
</script>

<template>
  <div class="ui-field" :class="{ 'ui-field--error': Boolean(error) }">
    <div v-if="label || $slots.labelRight" class="ui-field__head">
      <label v-if="label" :for="forId" class="ui-field__label">
        {{ label }}
        <span v-if="required" class="ui-field__req" aria-hidden="true">*</span>
      </label>
      <div v-if="$slots.labelRight" class="ui-field__right">
        <slot name="labelRight" />
      </div>
    </div>
    <slot />
    <p v-if="error" class="ui-field__error" role="alert">{{ error }}</p>
    <p v-else-if="hint" class="ui-field__hint">{{ hint }}</p>
  </div>
</template>

<style scoped>
.ui-field {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.ui-field__head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--space-2);
}

.ui-field__label {
  font-size: var(--text-sm);
  font-weight: 500;
  color: var(--text-secondary);
}

.ui-field__req {
  margin-left: 2px;
  color: var(--accent);
}

.ui-field__right {
  font-size: var(--text-xs);
  color: var(--text-faint);
}

.ui-field__hint {
  margin: 0;
  font-size: var(--text-xs);
  line-height: 1.5;
  color: var(--text-muted);
}

.ui-field__error {
  margin: 0;
  font-size: var(--text-xs);
  line-height: 1.5;
  color: var(--danger);
}

.ui-field--error :deep(.input),
.ui-field--error :deep(.select),
.ui-field--error :deep(.textarea) {
  border-color: var(--danger-border);
}
</style>
