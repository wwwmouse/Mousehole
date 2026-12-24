<script setup lang="ts">
import AppIcon from '@/components/AppIcon.vue'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiField from '@/components/ui/UiField.vue'
import UiSelect, { type UiSelectOption } from '@/components/ui/UiSelect.vue'
import type { RuntimeServicesConfig } from '@/api/types'

defineProps<{
  servicesConfig: RuntimeServicesConfig | null
  embProtocol: 'ollama' | 'openai'
  embBaseUrl: string
  embModel: string
  embApiKey: string
  ocrEnabled: boolean
  ocrBaseUrl: string
  ocrModel: string
  ocrApiKey: string
  saving: boolean
  reindexWarning: string | null
}>()

const emit = defineEmits<{
  'update:embProtocol': [value: 'ollama' | 'openai']
  'update:embBaseUrl': [value: string]
  'update:embModel': [value: string]
  'update:embApiKey': [value: string]
  'update:ocrEnabled': [value: boolean]
  'update:ocrBaseUrl': [value: string]
  'update:ocrModel': [value: string]
  'update:ocrApiKey': [value: string]
  save: []
}>()

const protocolOptions: UiSelectOption[] = [
  { value: 'ollama', label: 'Ollama 原生（/api/embed）' },
  { value: 'openai', label: 'OpenAI 兼容（/v1/embeddings）' },
]
</script>

<template>
  <section class="settings-section">
    <div class="section-intro">
      <h2 class="section-title">Embedding 与 OCR 运行时热配置</h2>
      <p class="section-desc">
        支持切换至云端 OpenAI 兼容 <code>/v1/embeddings</code>（例如硅基流动 <code>BAAI/bge-m3</code>）与云端视觉 OCR，免去本机常驻 Ollama，保存即刻生效（密钥仅存本机 <code>data/runtime_services.json</code>，POSIX 下 <code>0600</code>）。
      </p>
    </div>

    <div v-if="reindexWarning" class="panel panel--error" role="alert">
      <AppIcon name="alert" :size="16" />
      <div>
        <p class="panel--error__title">需要重建索引</p>
        <p class="panel--error__desc">{{ reindexWarning }}</p>
      </div>
    </div>

    <div class="provider-list">
      <div class="provider-block">
        <div class="provider-block__head">
          <div class="provider-block__title">
            <strong>Embedding 向量服务</strong>
            <UiBadge :tone="embProtocol === 'openai' ? 'accent' : 'neutral'" mono>
              {{ embProtocol }}
            </UiBadge>
          </div>
        </div>
        <div class="provider-grid">
          <UiField label="协议">
            <UiSelect
              :model-value="embProtocol"
              :options="protocolOptions"
              aria-label="Embedding 协议"
              @update:model-value="emit('update:embProtocol', $event as 'ollama' | 'openai')"
            />
          </UiField>
          <UiField label="Base URL">
            <input
              :value="embBaseUrl"
              type="text"
              class="input num"
              placeholder="https://api.siliconflow.cn/v1"
              @input="emit('update:embBaseUrl', ($event.target as HTMLInputElement).value)"
            />
          </UiField>
          <UiField label="模型名">
            <input
              :value="embModel"
              type="text"
              class="input num"
              placeholder="BAAI/bge-m3"
              @input="emit('update:embModel', ($event.target as HTMLInputElement).value)"
            />
          </UiField>
          <UiField
            label="API Key（OpenAI 协议必填）"
            :hint="servicesConfig?.embedding.masked_key ? `当前已保存：${servicesConfig.embedding.masked_key}` : '留空保持原值'"
          >
            <input
              :value="embApiKey"
              type="password"
              class="input num"
              placeholder="输入新 API Key…"
              autocomplete="off"
              @input="emit('update:embApiKey', ($event.target as HTMLInputElement).value)"
            />
          </UiField>
        </div>
      </div>

      <div class="provider-block">
        <div class="provider-block__head">
          <div class="provider-block__title">
            <strong>扫描件 OCR 视觉服务</strong>
            <UiBadge :tone="ocrEnabled ? 'success' : 'neutral'">
              {{ ocrEnabled ? '已启用' : '已关闭' }}
            </UiBadge>
          </div>
          <label class="ocr-toggle">
            <input
              :checked="ocrEnabled"
              type="checkbox"
              @change="emit('update:ocrEnabled', ($event.target as HTMLInputElement).checked)"
            />
            启用扫描件 OCR
          </label>
        </div>
        <div class="provider-grid">
          <UiField label="Base URL（OpenAI 兼容 /v1）">
            <input
              :value="ocrBaseUrl"
              type="text"
              class="input num"
              @input="emit('update:ocrBaseUrl', ($event.target as HTMLInputElement).value)"
            />
          </UiField>
          <UiField label="视觉模型名">
            <input
              :value="ocrModel"
              type="text"
              class="input num"
              @input="emit('update:ocrModel', ($event.target as HTMLInputElement).value)"
            />
          </UiField>
          <UiField
            label="API Key"
            :hint="servicesConfig?.ocr.masked_key ? `当前已保存：${servicesConfig.ocr.masked_key}` : '留空保持原值'"
          >
            <input
              :value="ocrApiKey"
              type="password"
              class="input num"
              placeholder="输入新 API Key…"
              autocomplete="off"
              @input="emit('update:ocrApiKey', ($event.target as HTMLInputElement).value)"
            />
          </UiField>
        </div>
      </div>
    </div>

    <div class="section-actions">
      <UiButton variant="primary" size="sm" :loading="saving" @click="emit('save')">
        保存热配置
      </UiButton>
    </div>
  </section>
</template>

<style scoped>
.settings-section {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.section-intro {
  padding-bottom: 12px;
  border-bottom: 1px solid var(--rule);
}

.section-title {
  margin: 0;
  font-size: var(--text-lg);
}

.section-desc {
  margin: 4px 0 0;
  font-size: var(--text-sm);
  color: var(--text-muted);
}

.provider-list {
  display: flex;
  flex-direction: column;
}

.provider-block {
  padding: 18px 0;
  border-bottom: 1px solid var(--rule);
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.provider-block:first-child {
  padding-top: 0;
}

.provider-block__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.provider-block__title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: var(--text-base);
}

.provider-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}

.ocr-toggle {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: var(--text-sm);
  color: var(--text-secondary);
  cursor: pointer;
}

.section-actions {
  display: flex;
  gap: 8px;
}
</style>
