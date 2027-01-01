<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'

export interface UiTabItem {
  id: string
  label: string
  count?: number
  disabled?: boolean
}

const props = withDefaults(
  defineProps<{
    modelValue: string
    items: UiTabItem[]
    ariaLabel?: string
    compact?: boolean
  }>(),
  {
    ariaLabel: '标签页',
    compact: false,
  },
)

const emit = defineEmits<{
  'update:modelValue': [value: string]
}>()

const listRef = ref<HTMLElement | null>(null)
const tabRefs = ref<Record<string, HTMLButtonElement | null>>({})
const indicatorStyle = ref<{ transform: string; width: string; opacity: number }>({
  transform: 'translateX(0px)',
  width: '0px',
  opacity: 0,
})

function setTabRef(id: string, el: unknown): void {
  tabRefs.value[id] = el instanceof HTMLButtonElement ? el : null
}

function updateIndicator(): void {
  const activeEl = tabRefs.value[props.modelValue]
  if (!activeEl) {
    indicatorStyle.value = { ...indicatorStyle.value, opacity: 0 }
    return
  }
  indicatorStyle.value = {
    transform: `translateX(${activeEl.offsetLeft}px)`,
    width: `${activeEl.offsetWidth}px`,
    opacity: 1,
  }
}

let resizeObserver: ResizeObserver | null = null

watch(
  () => [props.modelValue, props.items.map((i) => `${i.id}:${i.count ?? ''}`).join('|')],
  async () => {
    await nextTick()
    updateIndicator()
  },
)

onMounted(async () => {
  await nextTick()
  updateIndicator()
  if (listRef.value && typeof ResizeObserver !== 'undefined') {
    resizeObserver = new ResizeObserver(() => updateIndicator())
    resizeObserver.observe(listRef.value)
  }
})

onBeforeUnmount(() => {
  resizeObserver?.disconnect()
})

function select(item: UiTabItem): void {
  if (item.disabled || item.id === props.modelValue) return
  emit('update:modelValue', item.id)
}

function onKeydown(event: KeyboardEvent, index: number): void {
  const enabled = props.items
    .map((item, idx) => ({ item, idx }))
    .filter((entry) => !entry.item.disabled)
  if (enabled.length < 2) return
  const pos = enabled.findIndex((entry) => entry.idx === index)
  if (pos === -1) return

  let targetPos = pos
  if (event.key === 'ArrowRight') targetPos = (pos + 1) % enabled.length
  else if (event.key === 'ArrowLeft') targetPos = (pos - 1 + enabled.length) % enabled.length
  else if (event.key === 'Home') targetPos = 0
  else if (event.key === 'End') targetPos = enabled.length - 1
  else return

  event.preventDefault()
  const target = enabled[targetPos]
  if (target) {
    emit('update:modelValue', target.item.id)
    tabRefs.value[target.item.id]?.focus()
  }
}
</script>

<template>
  <div
    ref="listRef"
    class="ui-tabs"
    :class="{ 'ui-tabs--compact': compact }"
    role="tablist"
    :aria-label="ariaLabel"
  >
    <button
      v-for="(item, index) in items"
      :key="item.id"
      :ref="(el) => setTabRef(item.id, el)"
      type="button"
      role="tab"
      class="ui-tabs__tab"
      :class="{ 'ui-tabs__tab--active': modelValue === item.id }"
      :aria-selected="modelValue === item.id"
      :tabindex="modelValue === item.id ? 0 : -1"
      :disabled="item.disabled"
      @click="select(item)"
      @keydown="onKeydown($event, index)"
    >
      <span>{{ item.label }}</span>
      <span v-if="item.count !== undefined" class="ui-tabs__count num">
        {{ item.count }}
      </span>
    </button>
    <span class="ui-tabs__indicator" :style="indicatorStyle" aria-hidden="true" />
  </div>
</template>

<style scoped>
.ui-tabs {
  position: relative;
  display: flex;
  align-items: center;
  gap: var(--space-5);
  border-bottom: 1px solid var(--rule);
}

.ui-tabs--compact {
  gap: var(--space-4);
}

.ui-tabs__tab {
  position: relative;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 11px 2px;
  border: 0;
  background: transparent;
  color: var(--text-muted);
  font-size: var(--text-sm);
  font-weight: 500;
  white-space: nowrap;
  cursor: pointer;
  transition: color var(--dur-1) var(--ease-soft);
}

.ui-tabs--compact .ui-tabs__tab {
  padding: 9px 2px;
}

.ui-tabs__tab:hover:not(:disabled) {
  color: var(--text);
}

.ui-tabs__tab--active {
  color: var(--text);
  font-weight: 600;
}

.ui-tabs__tab:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.ui-tabs__indicator {
  position: absolute;
  left: 0;
  bottom: -1px;
  height: 2px;
  border-radius: 2px 2px 0 0;
  background: var(--accent);
  pointer-events: none;
  transition:
    transform 240ms var(--ease-out),
    width 240ms var(--ease-out),
    opacity 160ms var(--ease-soft);
}

.ui-tabs__count {
  padding: 1px 6px;
  border-radius: var(--radius-pill);
  background: var(--bg-subtle);
  color: var(--text-muted);
  font-size: 11px;
  line-height: 1.45;
  transition:
    background-color var(--dur-1) var(--ease-soft),
    color var(--dur-1) var(--ease-soft);
}

.ui-tabs__tab--active .ui-tabs__count {
  background: var(--accent-soft);
  color: var(--accent);
}
</style>
