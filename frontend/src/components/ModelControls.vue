<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'

import AppIcon from '@/components/AppIcon.vue'
import ParticleSlider from '@/components/ParticleSlider.vue'
import UiSelect, { type UiSelectOption } from '@/components/ui/UiSelect.vue'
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
const DEFAULT_MAX_TOKENS = 8192
const DEFAULT_CONTEXT_BUDGET = 32768

const workspace = computed(() => app.currentWorkspace)

const defaultModelHint = computed(() => {
  const def = app.defaultModel
  if (def?.provider && def?.model) return `${def.model}`
  return '默认模型'
})

const modelLabel = computed(() => {
  if (!modelValue.value) {
    const def = app.defaultModel
    return def?.model ? `默认 · ${def.model}` : '默认模型'
  }
  const [, model] = modelValue.value.split('::')
  return model || defaultModelHint.value
})

const modelOptions = computed<UiSelectOption[]>(() => [
  {
    value: '',
    label: app.defaultModel?.model
      ? `跟随默认（${app.defaultModel.provider} / ${app.defaultModel.model}）`
      : '跟随工作空间默认',
  },
  ...props.models.map((item) => ({
    value: `${item.provider}::${item.model}`,
    label: `${item.provider} / ${item.model}`,
  })),
])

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
    app.currentWorkspace?.default_temperature,
    app.currentWorkspace?.default_max_tokens,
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

async function saveModel(): Promise<void> {
  const current = props.task
  saving.value = true
  try {
    const [provider, model] = modelValue.value.split('::')
    const updated = await updateTask(current.id, {
      model_provider: provider || null,
      model_name: model || null,
    })
    emit('task-updated', updated)
  } catch (error) {
    emit('notify', errorMessage(error))
  } finally {
    saving.value = false
  }
}

async function save(): Promise<void> {
  const current = props.task
  saving.value = true
  try {
    const updated = await updateTask(current.id, {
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
  void saveModel()
}

function onPointerDownOutside(event: PointerEvent): void {
  const target = event.target as HTMLElement | null
  if (target?.closest('.model-controls')) return
  // UiSelect renders its dropdown via reka-ui SelectPortal directly on
  // document.body (outside .model-controls). Never close the panel while
  // clicking inside or while the portaled select dropdown is open.
  if (target?.closest('.ui-select-content, [data-reka-popper-content-wrapper]')) return
  if (document.querySelector('.ui-select-content')) return
  open.value = false
}

watch(open, (value) => {
  if (value) document.addEventListener('pointerdown', onPointerDownOutside)
  else document.removeEventListener('pointerdown', onPointerDownOutside)
})

onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', onPointerDownOutside)
  if (saveTimer) clearTimeout(saveTimer)
})
</script>

<template>
  <div class="model-controls">
    <button
      type="button"
      class="model-controls__trigger"
      :title="modelValue ? `当前模型：${modelValue.replace('::', ' / ')}` : '选择模型'"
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

      <div class="field">
        <span class="field__label">模型</span>
        <UiSelect
          v-model="modelValue"
          :options="modelOptions"
          aria-label="选择模型"
          @change="onModelChange"
        />
      </div>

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
        :max="16384"
        :step="256"
        unit=""
        min-label="512"
        max-label="16384"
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
.model-controls {
  position: relative;
  display: inline-flex;
}

.model-controls__trigger {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 30px;
  padding: 0 10px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--bg-subtle);
  color: var(--text-secondary);
  font-family: var(--font-mono);
  font-size: 11.5px;
  font-weight: 500;
  cursor: pointer;
  transition:
    border-color var(--dur-1) var(--ease-soft),
    background-color var(--dur-1) var(--ease-soft),
    color var(--dur-1) var(--ease-soft);
}

.model-controls__trigger svg {
  flex-shrink: 0;
  color: var(--text-muted);
}

.model-controls__trigger > svg:first-child {
  color: var(--accent);
}

.model-controls__trigger:hover {
  border-color: var(--accent-border);
  background: var(--accent-soft);
  color: var(--text);
}

.model-controls__name {
  max-width: 140px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.model-controls__panel {
  position: absolute;
  bottom: calc(100% + 10px);
  left: 0;
  z-index: var(--z-popover);
  display: flex;
  flex-direction: column;
  gap: 14px;
  width: 316px;
  padding: 16px;
  border: 1px solid var(--rule-strong);
  border-radius: var(--radius-lg);
  background: var(--bg-elevated);
  box-shadow: var(--shadow-lg), var(--surface-edge);
  animation: mc-in 200ms var(--ease-spring) both;
}

.model-controls__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding-bottom: 10px;
  border-bottom: 1px solid var(--rule);
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--text);
}

.model-controls__panel .field {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.model-controls__panel .field__label {
  font-size: var(--text-xs);
  font-weight: 500;
  color: var(--text-muted);
}

.model-controls__panel .select {
  height: 34px;
  padding: 0 28px 0 10px;
  font-family: var(--font-mono);
  font-size: var(--text-xs);
}

.model-controls__panel :deep(.pslider) {
  gap: 5px;
}

.model-controls__panel :deep(.pslider__label) {
  font-size: var(--text-xs);
  font-weight: 500;
  color: var(--text-secondary);
}

.model-controls__panel :deep(.pslider__value) {
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  font-variant-numeric: tabular-nums;
  color: var(--accent);
}

.model-controls__panel :deep(.pslider__track) {
  height: 20px;
}

.model-controls__panel :deep(.pslider__track)::before {
  height: 4px;
  background: var(--rule);
  box-shadow: none;
}

.model-controls__panel :deep(.pslider__fill) {
  height: 4px;
  background: var(--accent);
  box-shadow: none;
}

.model-controls__panel :deep(.pslider__thumb) {
  width: 13px;
  height: 13px;
  margin-left: -6.5px;
  border: 2px solid var(--accent);
  background: var(--bg-paper);
  box-shadow: var(--shadow-sm);
}

.model-controls__panel :deep(.pslider__bounds) {
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--text-faint);
}

@keyframes mc-in {
  from {
    opacity: 0;
    transform: translateY(6px) scale(0.97);
  }
}
</style>
