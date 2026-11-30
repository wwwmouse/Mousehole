<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'

import AppIcon from '@/components/AppIcon.vue'
import ParticleSlider from '@/components/ParticleSlider.vue'
import { updateTask, updateWorkspace } from '@/api/endpoints'
import type { ModelInfo, Task } from '@/api/types'
import { useAppStore } from '@/stores/app'
import { errorMessage } from '@/utils/errors'

const props = defineProps<{ task: Task; models: ModelInfo[] }>()
const emit = defineEmits<{ 'task-updated': [task: Task]; notify: [message: string] }>()

const app = useAppStore()

const open = ref(false)
const saving = ref(false)
const modelValue = ref('')
const temperature = ref(0.7)
const maxTokens = ref(4096)
const contextBudget = ref(32768)

const DEFAULT_TEMPERATURE = 0.7
const DEFAULT_MAX_TOKENS = 4096
const DEFAULT_CONTEXT_BUDGET = 32768

const workspace = computed(() => app.currentWorkspace)

const modelLabel = computed(() => {
  if (!modelValue.value) return '未选择模型'
  const [, model] = modelValue.value.split('::')
  return model || '未选择模型'
})

const effectiveProvider = computed(() => {
  const [provider] = modelValue.value.split('::')
  return provider || ''
})

let saveTimer: ReturnType<typeof setTimeout> | null = null

function syncFromTask(): void {
  const current = props.task
  modelValue.value = current.model_provider
    ? `${current.model_provider}::${current.model_name ?? ''}`
    : ''
  temperature.value =
    current.temperature ??
    app.currentWorkspace?.default_temperature ??
    DEFAULT_TEMPERATURE
  maxTokens.value =
    current.max_tokens ??
    app.currentWorkspace?.default_max_tokens ??
    DEFAULT_MAX_TOKENS
  contextBudget.value =
    app.currentWorkspace?.context_budget_tokens ?? DEFAULT_CONTEXT_BUDGET
}

watch(() => props.task.id, syncFromTask, { immediate: true })
watch(
  () => [
    props.task.temperature,
    props.task.max_tokens,
    props.task.model_provider,
    props.task.model_name,
  ],
  syncFromTask,
)
watch(
  () => app.currentWorkspace?.context_budget_tokens,
  (value) => {
    if (value != null) contextBudget.value = value
  },
)

function scheduleSave(): void {
  if (saveTimer) clearTimeout(saveTimer)
  saveTimer = setTimeout(() => {
    void save()
  }, 550)
}

async function save(): Promise<void> {
  const current = props.task
  saving.value = true
  try {
    const [provider, model] = modelValue.value.split('::')
    const updated = await updateTask(current.id, {
      model_provider: provider || null,
      model_name: model || null,
      temperature: temperature.value,
      max_tokens: maxTokens.value,
    })
    emit('task-updated', updated)
    if (workspace.value && contextBudget.value !== workspace.value.context_budget_tokens) {
      await updateWorkspace(workspace.value.id, {
        context_budget_tokens: contextBudget.value,
      })
      await app.loadWorkspace(true)
    }
  } catch (error) {
    emit('notify', errorMessage(error))
  } finally {
    saving.value = false
  }
}

function onModelChange(): void {
  void save()
}

function onClickOutside(event: MouseEvent): void {
  const target = event.target as HTMLElement | null
  if (target?.closest('.model-controls')) return
  open.value = false
}

watch(open, (value) => {
  if (value) document.addEventListener('click', onClickOutside)
  else document.removeEventListener('click', onClickOutside)
})

onBeforeUnmount(() => {
  document.removeEventListener('click', onClickOutside)
  if (saveTimer) clearTimeout(saveTimer)
})
</script>

<template>
  <div class="model-controls">
    <button
      type="button"
      class="model-controls__trigger"
      :title="modelValue ? `当前模型：${modelValue.replace('::', ' / ')}` : '选择模型'"
      data-glow
      @click.stop="open = !open"
    >
      <AppIcon name="sparkles" :size="13" />
      <span class="model-controls__name">{{ modelLabel }}</span>
      <AppIcon name="chevron-down" :size="12" />
    </button>

    <div v-if="open" class="model-controls__panel" @click.stop>
      <header class="model-controls__head">
        <span>模型与参数</span>
        <span v-if="saving" class="spinner spinner--sm" aria-hidden="true" />
      </header>

      <label class="field">
        <span class="field__label">模型</span>
        <select v-model="modelValue" class="select" @change="onModelChange">
          <option value="">未选择</option>
          <option
            v-for="item in models"
            :key="`${item.provider}::${item.model}`"
            :value="`${item.provider}::${item.model}`"
          >
            {{ item.provider }} / {{ item.model }}
          </option>
        </select>
      </label>

      <ParticleSlider
        v-model="temperature"
        label="Temperature"
        :min="0"
        :max="2"
        :step="0.1"
        :format="(value: number) => value.toFixed(1)"
        min-label="精确 0.0"
        max-label="发散 2.0"
        @update:model-value="scheduleSave"
      />
      <ParticleSlider
        v-model="maxTokens"
        label="Max tokens"
        :min="512"
        :max="8192"
        :step="256"
        unit=""
        min-label="512"
        max-label="8192"
        @update:model-value="scheduleSave"
      />
      <ParticleSlider
        v-model="contextBudget"
        label="上下文预算"
        :min="4000"
        :max="200000"
        :step="1000"
        min-label="4k"
        max-label="200k"
        @update:model-value="scheduleSave"
      />

    </div>
  </div>
</template>
<style scoped>
/* ModelControls — Aurora Glass
   Mono trigger in the composer bar, dark glass popover with accent focus
   ring and mono value readouts from the sliders. */

.model-controls {
  position: relative;
  display: inline-flex;
}

.model-controls__trigger {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 28px;
  padding: 0 9px;
  border: 1px solid var(--glass-border);
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.04);
  color: var(--text-secondary);
  font-family: var(--font-mono);
  font-size: 10.5px;
  font-weight: 500;
  letter-spacing: 0.01em;
  cursor: pointer;
  transition:
    border-color var(--dur-1) var(--ease-soft),
    background var(--dur-1) var(--ease-soft),
    color var(--dur-1) var(--ease-soft),
    box-shadow var(--dur-2) var(--ease-soft);
}

.model-controls__trigger svg {
  flex-shrink: 0;
  color: var(--text-faint);
  transition: color var(--dur-1) var(--ease-soft);
}

.model-controls__trigger > svg:first-child {
  color: var(--accent);
}

.model-controls__trigger:hover {
  border-color: var(--accent-border);
  background: rgba(122, 162, 255, 0.12);
  color: var(--text);
  box-shadow:
    0 0 0 1px rgba(122, 162, 255, 0.1),
    0 0 22px -10px rgba(34, 211, 238, 0.9);
}

.model-controls__trigger:hover svg {
  color: var(--accent-hover);
}

.model-controls__trigger:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}

.model-controls__name {
  max-width: 132px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* -------------------------------- popover -------------------------------- */

.model-controls__panel {
  position: absolute;
  bottom: calc(100% + 8px);
  left: 0;
  z-index: var(--z-popover);
  display: flex;
  flex-direction: column;
  gap: 12px;
  width: 308px;
  padding: 14px;
  border: 1px solid rgba(255, 255, 255, 0.11);
  border-radius: 14px;
  background:
    linear-gradient(
      160deg,
      rgba(255, 255, 255, 0.075) 0%,
      rgba(255, 255, 255, 0.022) 46%,
      rgba(255, 255, 255, 0.008) 100%
    ),
    rgba(10, 13, 22, 0.94);
  box-shadow:
    var(--shadow-lg),
    0 0 0 1px rgba(122, 162, 255, 0.08),
    inset 0 1px 0 rgba(255, 255, 255, 0.08);
  backdrop-filter: blur(var(--glass-blur)) saturate(140%);
  -webkit-backdrop-filter: blur(var(--glass-blur)) saturate(140%);
  animation: mc-in 180ms var(--ease-out) both;
}

/* aurora hairline across the top edge */
.model-controls__panel::before {
  content: '';
  position: absolute;
  inset: 0 0 auto;
  height: 1px;
  border-radius: 14px 14px 0 0;
  background: linear-gradient(
    90deg,
    transparent,
    rgba(122, 162, 255, 0.6),
    rgba(34, 211, 238, 0.4),
    transparent
  );
  pointer-events: none;
}

.model-controls__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding-bottom: 9px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.06);
  font-family: var(--font-mono);
  font-size: 9px;
  font-weight: 500;
  letter-spacing: 0.16em;
  text-transform: uppercase;
  color: var(--text-faint);
}

.model-controls__head .spinner {
  width: 12px;
  height: 12px;
}

/* ------------------------------- controls -------------------------------- */

.model-controls__panel .field {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.model-controls__panel .field__label {
  font-family: var(--font-mono);
  font-size: 8.5px;
  font-weight: 500;
  letter-spacing: 0.14em;
  text-transform: uppercase;
  color: var(--text-faint);
}

.model-controls__panel .select {
  height: 32px;
  padding: 0 28px 0 10px;
  border-radius: 8px;
  font-family: var(--font-mono);
  font-size: 11.5px;
  letter-spacing: 0;
}

/* ParticleSlider readouts inside the panel: mono, compact, aqua values */
.model-controls__panel :deep(.pslider) {
  gap: 5px;
}

.model-controls__panel :deep(.pslider__label) {
  font-family: var(--font-mono);
  font-size: 9px;
  font-weight: 500;
  letter-spacing: 0.12em;
  text-transform: uppercase;
  color: var(--text-muted);
}

.model-controls__panel :deep(.pslider__hint) {
  font-size: 10.5px;
  line-height: 1.45;
  color: var(--text-faint);
}

.model-controls__panel :deep(.pslider__value) {
  font-family: var(--font-mono);
  font-size: 11px;
  font-variant-numeric: tabular-nums;
  letter-spacing: 0.02em;
  color: var(--aqua);
}

.model-controls__panel :deep(.pslider__track) {
  height: 20px;
}

.model-controls__panel :deep(.pslider__track)::before {
  height: 3px;
  background: rgba(255, 255, 255, 0.06);
  box-shadow: inset 0 0 0 1px rgba(255, 255, 255, 0.07);
}

.model-controls__panel :deep(.pslider__fill) {
  height: 3px;
  background: var(--gradient-accent);
  box-shadow: 0 0 12px -2px rgba(34, 211, 238, 0.75);
}

.model-controls__panel :deep(.pslider__thumb) {
  width: 11px;
  height: 11px;
  margin-left: -5.5px;
  border-width: 1.5px;
  border-color: var(--aqua);
  background: var(--bg-deep);
  box-shadow:
    0 0 0 3px rgba(34, 211, 238, 0.12),
    0 0 14px rgba(34, 211, 238, 0.6);
}

.model-controls__panel :deep(.pslider__bounds) {
  font-family: var(--font-mono);
  font-size: 8.5px;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--text-faint);
}

@keyframes mc-in {
  from {
    opacity: 0;
    transform: translateY(6px) scale(0.99);
  }
}

@media (prefers-reduced-motion: reduce) {
  .model-controls__panel {
    animation: none;
  }

  .model-controls__trigger {
    transition: none;
  }
}
</style>
