<script setup lang="ts">
import AppIcon from '@/components/AppIcon.vue'

withDefaults(
  defineProps<{
    icon?: string
    title: string
    description?: string | null
    compact?: boolean
  }>(),
  { icon: 'sparkles', description: null, compact: false },
)
</script>

<template>
  <div class="empty-state" :class="{ 'empty-state--compact': compact }">
    <div class="empty-state__icon">
      <AppIcon :name="icon" :size="20" />
    </div>
    <p class="empty-state__title">{{ title }}</p>
    <p v-if="description" class="empty-state__desc">{{ description }}</p>
    <div v-if="$slots.default" class="empty-state__actions">
      <slot />
    </div>
  </div>
</template>
<style scoped>
.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 9px;
  padding: 56px 24px;
  text-align: center;
}

.empty-state--compact {
  padding: 30px 16px;
}

.empty-state__icon {
  display: grid;
  place-items: center;
  width: 44px;
  height: 44px;
  margin-bottom: 6px;
  border: 1px solid rgba(122, 162, 255, 0.24);
  border-radius: 13px;
  background: linear-gradient(150deg, rgba(79, 124, 255, 0.2), rgba(34, 211, 238, 0.06));
  color: var(--accent-hover);
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.14),
    0 0 28px -10px rgba(79, 124, 255, 0.9);
}

.empty-state--compact .empty-state__icon {
  width: 36px;
  height: 36px;
  border-radius: 11px;
}

.empty-state__title {
  margin: 0;
  font-size: 14.5px;
  font-weight: 620;
  letter-spacing: -0.015em;
  color: var(--text);
}

.empty-state__desc {
  margin: 0;
  max-width: 420px;
  font-size: 12.5px;
  line-height: 1.65;
  color: var(--text-muted);
}

.empty-state__actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 8px;
  margin-top: 8px;
}
</style>
