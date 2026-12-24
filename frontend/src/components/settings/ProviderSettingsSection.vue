<script setup lang="ts">
import { ref } from 'vue'

import AppIcon from '@/components/AppIcon.vue'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiField from '@/components/ui/UiField.vue'
import UiSkeleton from '@/components/ui/UiSkeleton.vue'
import {
  createProvider,
  deleteProvider,
  testProvider,
  updateProvider,
} from '@/api/endpoints'
import type {
  Provider,
  ProviderTemplate,
  ProviderTestResult,
  ProviderUpdate,
} from '@/api/types'
import { useAppStore } from '@/stores/app'
import { errorMessage } from '@/utils/errors'

const props = defineProps<{
  providers: Provider[]
  templates: ProviderTemplate[]
  loading: boolean
  error: string | null
}>()

const emit = defineEmits<{
  reload: []
}>()

const app = useAppStore()

const keyDraft = ref<Record<string, string>>({})
const baseUrlDraft = ref<Record<string, string>>({})
const savingProvider = ref<string | null>(null)
const testingProvider = ref<string | null>(null)
const testResults = ref<Record<string, ProviderTestResult | null>>({})

const newProviderName = ref('')
const newProviderLabel = ref('')
const newProviderBaseUrl = ref('')
const newProviderKey = ref('')
const newProviderModels = ref('')
const creatingProvider = ref(false)
const deletingProvider = ref<string | null>(null)

function getBaseUrl(provider: Provider): string {
  return baseUrlDraft.value[provider.name] ?? provider.base_url
}

function setBaseUrl(name: string, value: string): void {
  baseUrlDraft.value[name] = value
}

function getKeyDraft(name: string): string {
  return keyDraft.value[name] ?? ''
}

function setKeyDraft(name: string, value: string): void {
  keyDraft.value[name] = value
}

async function saveProvider(name: string): Promise<void> {
  const provider = props.providers.find((item) => item.name === name)
  if (!provider) return
  const payload: ProviderUpdate = {}
  const key = (keyDraft.value[name] ?? '').trim()
  const baseUrl = getBaseUrl(provider).trim()
  if (key) payload.api_key = key
  if (baseUrl && baseUrl !== provider.base_url) payload.base_url = baseUrl
  if (!payload.api_key && !payload.base_url) {
    if (provider.configured) {
      app.notify('info', '没有需要保存的修改')
      return
    }
    payload.base_url = baseUrl || provider.base_url
  }
  savingProvider.value = name
  try {
    const updated = await updateProvider(name, payload)
    keyDraft.value[name] = ''
    app.notify(
      updated.configured ? 'success' : 'info',
      updated.configured ? `${name} 配置已保存` : `${name} 已保存，尚未填写 API Key`,
    )
    emit('reload')
  } catch (err) {
    app.notifyError(err)
  } finally {
    savingProvider.value = null
  }
}

async function runTest(name: string): Promise<void> {
  testingProvider.value = name
  testResults.value[name] = null
  try {
    const res = await testProvider(name)
    testResults.value[name] = res
    if (res.ok) emit('reload')
  } catch (err) {
    testResults.value[name] = { ok: false, message: errorMessage(err) }
  } finally {
    testingProvider.value = null
  }
}

function applyTemplate(tpl: ProviderTemplate): void {
  newProviderName.value = tpl.name
  newProviderLabel.value = tpl.label
  newProviderBaseUrl.value = tpl.base_url
  newProviderModels.value = tpl.models.join(', ')
}

async function handleCreateProvider(): Promise<void> {
  const name = newProviderName.value.trim().toLowerCase()
  const baseUrl = newProviderBaseUrl.value.trim()
  if (!name || !baseUrl) {
    app.notify('error', '请填写 Provider 标识与 Base URL')
    return
  }
  creatingProvider.value = true
  try {
    const models = newProviderModels.value
      .split(/[,，\n]/)
      .map((s) => s.trim())
      .filter(Boolean)
    await createProvider({
      name,
      label: newProviderLabel.value.trim() || name,
      base_url: baseUrl,
      api_key: newProviderKey.value.trim(),
      models,
    })
    newProviderName.value = ''
    newProviderLabel.value = ''
    newProviderBaseUrl.value = ''
    newProviderKey.value = ''
    newProviderModels.value = ''
    app.notify('success', `已添加自定义 Provider「${name}」`)
    emit('reload')
  } catch (err) {
    app.notifyError(err)
  } finally {
    creatingProvider.value = false
  }
}

async function handleDeleteProvider(name: string): Promise<void> {
  deletingProvider.value = name
  try {
    await deleteProvider(name)
    app.notify('success', `已删除自定义 Provider「${name}」`)
    emit('reload')
  } catch (err) {
    app.notifyError(err)
  } finally {
    deletingProvider.value = null
  }
}
</script>

<template>
  <section class="settings-section">
    <div class="section-intro">
      <h2 class="section-title">模型供应商</h2>
      <p class="section-desc">
        API Key 仅保存在本机 <code>data/provider_config.json</code>，接口只返回掩码。
      </p>
    </div>

    <UiSkeleton v-if="loading" variant="card" :rows="3" />

    <div v-else-if="error" class="panel panel--error">
      <AppIcon name="alert" :size="16" />
      <div>
        <p class="panel--error__title">加载失败</p>
        <p class="panel--error__desc">{{ error }}</p>
      </div>
      <UiButton variant="ghost" size="sm" @click="emit('reload')">重试</UiButton>
    </div>

    <div v-else class="provider-list">
      <div v-for="provider in providers" :key="provider.name" class="provider-block">
        <div class="provider-block__head">
          <div class="provider-block__title">
            <strong>{{ provider.name }}</strong>
            <UiBadge :tone="provider.configured ? 'success' : 'neutral'" dot>
              {{ provider.configured ? '已配置' : '未配置' }}
            </UiBadge>
          </div>
          <span class="provider-block__models num">
            {{ provider.models.join(' · ') || '默认模型' }}
          </span>
        </div>

        <div class="provider-grid">
          <UiField label="Base URL">
            <input
              :value="getBaseUrl(provider)"
              type="text"
              class="input num"
              @input="setBaseUrl(provider.name, ($event.target as HTMLInputElement).value)"
            />
          </UiField>
          <UiField
            v-if="provider.kind !== 'ollama'"
            label="API Key"
            :hint="provider.masked_key ? `当前已保存：${provider.masked_key}` : '留空保持原值'"
          >
            <input
              :value="getKeyDraft(provider.name)"
              type="password"
              class="input num"
              placeholder="输入新 API Key…"
              autocomplete="off"
              @input="setKeyDraft(provider.name, ($event.target as HTMLInputElement).value)"
            />
          </UiField>
        </div>

        <div class="provider-actions">
          <UiButton
            variant="primary"
            size="sm"
            :loading="savingProvider === provider.name"
            @click="saveProvider(provider.name)"
          >
            保存配置
          </UiButton>
          <UiButton
            variant="secondary"
            size="sm"
            :loading="testingProvider === provider.name"
            @click="runTest(provider.name)"
          >
            测试连接
          </UiButton>
          <UiButton
            v-if="provider.is_builtin === false"
            variant="ghost"
            size="sm"
            :loading="deletingProvider === provider.name"
            @click="handleDeleteProvider(provider.name)"
          >
            删除
          </UiButton>
          <span
            v-if="testResults[provider.name]"
            class="test-result"
            :class="testResults[provider.name]?.ok ? 'test-result--ok' : 'test-result--fail'"
          >
            {{ testResults[provider.name]?.message }}
          </span>
        </div>
      </div>

      <div class="provider-block">
        <div class="provider-block__head">
          <div class="provider-block__title">
            <strong>添加自定义 OpenAI 兼容服务</strong>
            <UiBadge tone="neutral">模板快选</UiBadge>
          </div>
        </div>
        <div v-if="templates.length" class="provider-actions provider-actions--wrap">
          <UiButton
            v-for="tpl in templates"
            :key="tpl.name"
            variant="ghost"
            size="sm"
            @click="applyTemplate(tpl)"
          >
            {{ tpl.label }}
          </UiButton>
        </div>
        <div class="provider-grid">
          <UiField label="标识（slug，如 siliconflow）">
            <input v-model="newProviderName" type="text" class="input num" placeholder="siliconflow" />
          </UiField>
          <UiField label="显示名称">
            <input v-model="newProviderLabel" type="text" class="input" placeholder="硅基流动" />
          </UiField>
          <UiField label="Base URL">
            <input v-model="newProviderBaseUrl" type="text" class="input num" placeholder="https://api.siliconflow.cn/v1" />
          </UiField>
          <UiField label="API Key（本地服务可留空）">
            <input v-model="newProviderKey" type="password" class="input num" placeholder="sk-..." autocomplete="off" />
          </UiField>
          <UiField label="模型列表（逗号分隔，可后测拉取）">
            <input v-model="newProviderModels" type="text" class="input num" placeholder="Qwen/Qwen2.5-72B-Instruct" />
          </UiField>
        </div>
        <div class="provider-actions">
          <UiButton variant="primary" size="sm" :loading="creatingProvider" @click="handleCreateProvider">
            添加 Provider
          </UiButton>
          <span class="section-desc">API Key 明文保存在本机 data/provider_config.json（POSIX 下 0600），请勿提交至仓库。</span>
        </div>
      </div>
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
  text-transform: capitalize;
}

.provider-block__models {
  font-size: var(--text-xs);
  color: var(--text-faint);
}

.provider-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}

.provider-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.provider-actions--wrap {
  flex-wrap: wrap;
}

.test-result {
  font-size: var(--text-xs);
}

.test-result--ok {
  color: var(--success);
}

.test-result--fail {
  color: var(--danger);
}
</style>
