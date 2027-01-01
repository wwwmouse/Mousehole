<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'

import { clampSplitWidth } from '@/utils/ui'

const props = withDefaults(
  defineProps<{
    /** Which side holds the resizable secondary pane. */
    side?: 'left' | 'right'
    /** Width of the secondary pane in pixels. */
    modelValue?: number
    min?: number
    max?: number
    collapsed?: boolean
    resizable?: boolean
  }>(),
  {
    side: 'right',
    modelValue: 320,
    min: 240,
    max: 520,
    collapsed: false,
    resizable: true,
  },
)

const emit = defineEmits<{
  'update:modelValue': [width: number]
}>()

const dragging = ref(false)
let startX = 0
let startWidth = 0

const paneWidth = computed(() =>
  clampSplitWidth(props.modelValue, props.min, props.max),
)

const paneStyle = computed(() => ({
  width: `${paneWidth.value}px`,
}))

function onPointerMove(event: PointerEvent): void {
  if (!dragging.value) return
  const delta = event.clientX - startX
  const raw = props.side === 'left' ? startWidth + delta : startWidth - delta
  emit('update:modelValue', clampSplitWidth(raw, props.min, props.max))
}

function stopDrag(): void {
  if (!dragging.value) return
  dragging.value = false
  document.body.style.userSelect = ''
  document.body.style.cursor = ''
  window.removeEventListener('pointermove', onPointerMove)
  window.removeEventListener('pointerup', stopDrag)
  window.removeEventListener('pointercancel', stopDrag)
  window.removeEventListener('blur', stopDrag)
}

function startDrag(event: PointerEvent): void {
  if (!props.resizable || props.collapsed) return
  event.preventDefault()
  dragging.value = true
  startX = event.clientX
  startWidth = paneWidth.value
  document.body.style.userSelect = 'none'
  document.body.style.cursor = 'col-resize'
  window.addEventListener('pointermove', onPointerMove)
  window.addEventListener('pointerup', stopDrag)
  window.addEventListener('pointercancel', stopDrag)
  window.addEventListener('blur', stopDrag)
}

onBeforeUnmount(() => {
  stopDrag()
})
</script>

<template>
  <div
    class="ui-split"
    :class="[
      `ui-split--${side}`,
      { 'ui-split--dragging': dragging, 'ui-split--collapsed': collapsed },
    ]"
  >
    <template v-if="side === 'left'">
      <aside v-if="!collapsed" class="ui-split__secondary" :style="paneStyle">
        <slot name="secondary" />
      </aside>
      <div
        v-if="!collapsed && resizable"
        class="ui-split__handle"
        role="separator"
        aria-orientation="vertical"
        aria-label="调整栏宽"
        @pointerdown="startDrag"
      />
      <div class="ui-split__primary">
        <slot name="primary" />
      </div>
    </template>

    <template v-else>
      <div class="ui-split__primary">
        <slot name="primary" />
      </div>
      <div
        v-if="!collapsed && resizable"
        class="ui-split__handle"
        role="separator"
        aria-orientation="vertical"
        aria-label="调整栏宽"
        @pointerdown="startDrag"
      />
      <aside v-if="!collapsed" class="ui-split__secondary" :style="paneStyle">
        <slot name="secondary" />
      </aside>
    </template>
  </div>
</template>

<style scoped>
.ui-split {
  display: flex;
  width: 100%;
  height: 100%;
  min-height: 0;
  min-width: 0;
  overflow: hidden;
}

.ui-split__primary {
  flex: 1 1 0;
  min-width: 0;
  min-height: 0;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}

.ui-split__secondary {
  flex: 0 0 auto;
  min-width: 0;
  min-height: 0;
  overflow: hidden;
  display: flex;
  flex-direction: column;
  background: var(--bg-sunken);
}

.ui-split--left .ui-split__secondary {
  border-right: 1px solid var(--rule);
}

.ui-split--right .ui-split__secondary {
  border-left: 1px solid var(--rule);
}

.ui-split__handle {
  position: relative;
  flex: 0 0 1px;
  width: 1px;
  margin: 0 -2px;
  padding: 0 2px;
  cursor: col-resize;
  z-index: 2;
}

.ui-split__handle::after {
  content: '';
  position: absolute;
  top: 0;
  bottom: 0;
  left: 50%;
  width: 1px;
  background: transparent;
  transition: background var(--dur-1) var(--ease-soft);
}

.ui-split__handle:hover::after,
.ui-split--dragging .ui-split__handle::after {
  width: 2px;
  margin-left: -0.5px;
  background: var(--accent);
}
</style>
