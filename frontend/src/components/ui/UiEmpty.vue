<script setup lang="ts">
import AppIcon from '@/components/AppIcon.vue'

withDefaults(
  defineProps<{
    title: string
    description?: string
    icon?: string
    compact?: boolean
  }>(),
  {
    description: undefined,
    icon: undefined,
    compact: false,
  },
)
</script>

<template>
  <div class="ui-empty" :class="{ 'ui-empty--compact': compact }">
    <div v-if="icon" class="ui-empty__icon" aria-hidden="true">
      <AppIcon :name="icon" :size="compact ? 17 : 21" />
    </div>
    <p class="ui-empty__title">{{ title }}</p>
    <p v-if="description" class="ui-empty__desc">{{ description }}</p>
    <div v-if="$slots.actions" class="ui-empty__actions">
      <slot name="actions" />
    </div>
  </div>
</template>

<style scoped>
/* Airy, borderless editorial empty state — never creates box-in-box nesting */
.ui-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 56px var(--space-6);
  text-align: center;
}

.ui-empty--compact {
  padding: 26px var(--space-4);
}

.ui-empty__icon {
  display: grid;
  place-items: center;
  width: 42px;
  height: 42px;
  margin-bottom: 4px;
  border-radius: 50%;
  background: var(--accent-soft);
  color: var(--accent);
}

.ui-empty--compact .ui-empty__icon {
  width: 34px;
  height: 34px;
}

.ui-empty__title {
  margin: 0;
  font-size: var(--text-md);
  font-weight: 600;
  color: var(--text);
}

.ui-empty--compact .ui-empty__title {
  font-size: var(--text-base);
}

.ui-empty__desc {
  margin: 0;
  max-width: 400px;
  font-size: var(--text-sm);
  line-height: 1.65;
  color: var(--text-muted);
}

.ui-empty__actions {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  margin-top: var(--space-2);
}
</style>
