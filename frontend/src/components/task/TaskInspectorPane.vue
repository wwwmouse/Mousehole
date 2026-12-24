<script setup lang="ts">
import { computed } from 'vue'
import TaskArtifacts from '@/components/TaskArtifacts.vue'
import UiField from '@/components/ui/UiField.vue'
import UiSelect, { type UiSelectOption } from '@/components/ui/UiSelect.vue'
import UiTabs from '@/components/ui/UiTabs.vue'
import { useAppStore } from '@/stores/app'
import type { CitationSelection, ModelInfo, Project, Task } from '@/api/types'
import { formatDateTime } from '@/utils/format'

export type InspectorTab = 'artifacts' | 'settings'

const app = useAppStore()

const props = defineProps<{
  activeTab: InspectorTab
  task: Task
  project: Project | null
  allProjects: Project[]
  bindingProjectId: string
  binding: boolean
  models: ModelInfo[]
  selectedModel: string
  modelSaving: boolean
  temperatureDraft: string
  maxTokensDraft: string
  paramsSaving: boolean
  artifactsRefreshKey?: number
}>()

const emit = defineEmits<{
  'update:activeTab': [tab: InspectorTab]
  'update:bindingProjectId': [id: string]
  'update:selectedModel': [key: string]
  'update:temperatureDraft': [val: string]
  'update:maxTokensDraft': [val: string]
  'bind-project': []
  'change-model': []
  'save-params': []
  'open-source-message': [messageId: string]
  'open-citation': [payload: CitationSelection]
}>()

const tabs = [
  { id: 'artifacts', label: '成果' },
  { id: 'settings', label: '配置' },
]

function modelKey(provider: string, model: string): string {
  return `${provider}::${model}`
}

const projectOptions = computed<UiSelectOption[]>(() => [
  { value: '', label: '选择要绑定的项目…' },
  ...props.allProjects.map((item) => ({ value: item.id, label: item.name })),
])

const modelOptions = computed<UiSelectOption[]>(() => [
  {
    value: '',
    label: app.defaultModel?.model
      ? `跟随默认（${app.defaultModel.provider} / ${app.defaultModel.model}）`
      : '跟随工作空间默认',
  },
  ...props.models.map((item) => ({
    value: modelKey(item.provider, item.model),
    label: `${item.provider} / ${item.model}`,
  })),
])
</script>

<template>
  <div class="inspector">
    <div class="inspector__head">
      <UiTabs
        :model-value="activeTab"
        :items="tabs"
        aria-label="检查器分区"
        compact
        @update:model-value="emit('update:activeTab', $event as InspectorTab)"
      />
    </div>

    <div class="inspector__body">
      <div v-if="activeTab === 'artifacts'" class="inspector__artifacts">
        <TaskArtifacts
          :task-id="task.id"
          :refresh-key="artifactsRefreshKey"
          @open-source-message="emit('open-source-message', $event)"
          @open-citation="emit('open-citation', $event)"
        />
      </div>

      <div v-else class="inspector__settings">
        <section class="setting-block">
          <h3 class="setting-block__title">所属项目</h3>
          <template v-if="task.project_id">
            <p class="setting-block__value">
              {{ project?.name ?? task.project_id }}
            </p>
            <p class="setting-block__hint">已绑定项目，不可更改或解除。</p>
          </template>
          <template v-else>
            <div class="setting-inline">
              <UiSelect
                :model-value="bindingProjectId"
                :options="projectOptions"
                placeholder="选择要绑定的项目…"
                aria-label="选择要绑定的项目"
                :disabled="binding"
                @update:model-value="emit('update:bindingProjectId', $event)"
              />
              <button
                type="button"
                class="btn btn--primary btn--sm"
                :disabled="binding || !bindingProjectId"
                @click="emit('bind-project')"
              >
                <span v-if="binding" class="spinner spinner--sm" />
                绑定
              </button>
            </div>
            <p class="setting-block__hint">绑定后自动继承项目文件作为可用上下文。</p>
          </template>
        </section>

        <section class="setting-block">
          <h3 class="setting-block__title">默认模型</h3>
          <UiField label="模型选择" hint="修改后对本任务后续对话生效。">
            <UiSelect
              :model-value="selectedModel"
              :options="modelOptions"
              aria-label="模型选择"
              :disabled="modelSaving || models.length === 0"
              @update:model-value="
                emit('update:selectedModel', $event);
                emit('change-model')
              "
            />
          </UiField>
        </section>

        <section class="setting-block">
          <h3 class="setting-block__title">生成参数</h3>
          <div class="param-grid">
            <UiField label="Temperature" hint="0 ~ 2，留空走默认">
              <input
                :value="temperatureDraft"
                type="number"
                step="0.1"
                min="0"
                max="2"
                class="input num"
                :placeholder="`默认 (${app.currentWorkspace?.default_temperature ?? 0.7})`"
                @input="emit('update:temperatureDraft', ($event.target as HTMLInputElement).value)"
              />
            </UiField>
            <UiField label="Max Tokens" hint="1 ~ 32000，留空走默认">
              <input
                :value="maxTokensDraft"
                type="number"
                step="256"
                min="1"
                max="32000"
                class="input num"
                :placeholder="`默认 (${app.currentWorkspace?.default_max_tokens ?? 8192})`"
                @input="emit('update:maxTokensDraft', ($event.target as HTMLInputElement).value)"
              />
            </UiField>
          </div>
          <div class="setting-actions">
            <button
              type="button"
              class="btn btn--secondary btn--sm"
              :disabled="paramsSaving"
              @click="emit('save-params')"
            >
              <span v-if="paramsSaving" class="spinner spinner--sm" />
              保存参数
            </button>
          </div>
        </section>

        <section class="setting-block setting-block--meta">
          <h3 class="setting-block__title">元信息</h3>
          <dl class="meta-dl">
            <div>
              <dt>创建时间</dt>
              <dd class="num">{{ formatDateTime(task.created_at) }}</dd>
            </div>
            <div v-if="task.usage?.total_tokens">
              <dt>累计 Token</dt>
              <dd class="num">{{ task.usage.total_tokens }}</dd>
            </div>
          </dl>
        </section>
      </div>
    </div>
  </div>
</template>

<style scoped>
.inspector {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
  overflow: hidden;
  background: var(--bg-sunken);
}

.inspector__head {
  padding: 0 16px;
  background: var(--bg-paper);
  flex-shrink: 0;
}

.inspector__body {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 16px;
}

.inspector__settings {
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.setting-block {
  padding-bottom: 16px;
  border-bottom: 1px solid var(--rule);
}

.setting-block:last-child {
  border-bottom: 0;
  padding-bottom: 0;
}

.setting-block__title {
  margin: 0 0 10px;
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--text-muted);
  letter-spacing: 0.04em;
}

.setting-block__value {
  margin: 0 0 4px;
  font-size: var(--text-base);
  font-weight: 600;
  color: var(--text);
}

.setting-block__hint {
  margin: 6px 0 0;
  font-size: var(--text-xs);
  color: var(--text-faint);
}

.setting-inline {
  display: flex;
  gap: 8px;
  align-items: center;
}

.param-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
}

.setting-actions {
  margin-top: 12px;
}

.meta-dl {
  margin: 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
  font-size: var(--text-xs);
}

.meta-dl > div {
  display: flex;
  justify-content: space-between;
  gap: 8px;
}

.meta-dl dt {
  color: var(--text-faint);
}

.meta-dl dd {
  margin: 0;
  color: var(--text-secondary);
}
</style>
