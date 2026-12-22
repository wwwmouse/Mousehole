<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'

import AppIcon from '@/components/AppIcon.vue'
import LoadingState from '@/components/LoadingState.vue'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiField from '@/components/ui/UiField.vue'
import pkg from '../../package.json'
import {
  createProvider,
  deleteProvider,
  getRuntimeServices,
  getSystemDiagnostics,
  listModels,
  listProviders,
  listProviderTemplates,
  setDefaultModel,
  testProvider,
  updateProvider,
  updateRuntimeServices,
  updateWorkspace,
} from '@/api/endpoints'
import type {
  ModelInfo,
  Provider,
  ProviderTemplate,
  ProviderTestResult,
  ProviderUpdate,
  RuntimeServicesConfig,
  SystemDiagnostics,
} from '@/api/types'
import { useAppStore } from '@/stores/app'
import { errorMessage } from '@/utils/errors'
import { formatDateTime } from '@/utils/format'

type SectionKey = 'appearance' | 'providers' | 'services' | 'defaults' | 'diagnostics' | 'workspace' | 'about'

const app = useAppStore()
const activeSection = ref<SectionKey>('providers')

const workspaceName = ref('')
const saving = ref(false)
const saveError = ref<string | null>(null)

const defaultTemperatureDraft = ref('')
const defaultMaxTokensDraft = ref('')
const contextBudgetDraft = ref('')
const savingDefaults = ref(false)

const providers = ref<Provider[]>([])
const availableModels = ref<ModelInfo[]>([])
const loadingProviders = ref(true)
const providerError = ref<string | null>(null)
const keyDraft = ref<Record<string, string>>({})
const baseUrlDraft = ref<Record<string, string>>({})
const savingProvider = ref<string | null>(null)
const testingProvider = ref<string | null>(null)
const testResults = ref<Record<string, ProviderTestResult | null>>({})
const defaultModelDraft = ref('')
const savingDefaultModel = ref(false)

const templates = ref<ProviderTemplate[]>([])
const newProviderName = ref('')
const newProviderLabel = ref('')
const newProviderBaseUrl = ref('')
const newProviderKey = ref('')
const newProviderModels = ref('')
const creatingProvider = ref(false)
const deletingProvider = ref<string | null>(null)

const servicesConfig = ref<RuntimeServicesConfig | null>(null)
const embProtocol = ref<'ollama' | 'openai'>('ollama')
const embBaseUrl = ref('')
const embModel = ref('')
const embApiKey = ref('')
const ocrEnabled = ref(true)
const ocrBaseUrl = ref('')
const ocrModel = ref('')
const ocrApiKey = ref('')
const savingServices = ref(false)
const reindexWarning = ref<string | null>(null)

const diagnostics = ref<SystemDiagnostics | null>(null)
const runningDiagnostics = ref(false)

const workspace = computed(() => app.currentWorkspace)
const configuredCount = computed(
  () => providers.value.filter((item) => item.configured).length,
)
const canSave = computed(() => {
  const name = workspaceName.value.trim()
  if (!workspace.value) return false
  return name.length > 0 && name !== workspace.value.name && !saving.value
})

const sections: { id: SectionKey; label: string }[] = [
  { id: 'providers', label: '模型 Provider' },
  { id: 'services', label: 'Embedding / OCR' },
  { id: 'defaults', label: '默认模型与参数' },
  { id: 'diagnostics', label: '系统健康检查' },
  { id: 'appearance', label: '外观主题' },
  { id: 'workspace', label: '工作空间' },
  { id: 'about', label: '关于' },
]

watch(
  () => app.currentWorkspace?.id,
  () => {
    const current = app.currentWorkspace
    workspaceName.value = current?.name ?? ''
    defaultTemperatureDraft.value =
      current?.default_temperature != null ? String(current.default_temperature) : ''
    defaultMaxTokensDraft.value =
      current?.default_max_tokens != null ? String(current.default_max_tokens) : ''
    contextBudgetDraft.value =
      current?.context_budget_tokens != null ? String(current.context_budget_tokens) : ''
    saveError.value = null
  },
  { immediate: true },
)

async function saveWorkspace(): Promise<void> {
  const name = workspaceName.value.trim()
  if (!name) {
    saveError.value = '工作空间名称不能为空'
    return
  }
  saving.value = true
  saveError.value = null
  try {
    const updated = await app.renameWorkspace(name)
    app.notify('success', `工作空间名称已更新为「${updated.name}」`)
  } catch (error) {
    saveError.value = errorMessage(error)
    app.notifyError(error)
  } finally {
    saving.value = false
  }
}

async function reloadWorkspace(): Promise<void> {
  await app.loadWorkspace(true)
  workspaceName.value = app.currentWorkspace?.name ?? ''
}

async function saveDefaults(): Promise<void> {
  const current = app.currentWorkspace
  if (!current) return
  const temperature =
    defaultTemperatureDraft.value.trim() === '' ? null : Number(defaultTemperatureDraft.value)
  const maxTokens =
    defaultMaxTokensDraft.value.trim() === '' ? null : Number(defaultMaxTokensDraft.value)
  const contextBudget =
    contextBudgetDraft.value.trim() === '' ? null : Number(contextBudgetDraft.value)
  if (temperature !== null && (Number.isNaN(temperature) || temperature < 0 || temperature > 2)) {
    app.notify('error', 'Temperature 需在 0 到 2 之间')
    return
  }
  if (maxTokens !== null && (!Number.isInteger(maxTokens) || maxTokens < 1 || maxTokens > 32000)) {
    app.notify('error', 'Max tokens 需为 1 到 32000 的整数')
    return
  }
  if (
    contextBudget !== null &&
    (!Number.isInteger(contextBudget) || contextBudget < 2000 || contextBudget > 1000000)
  ) {
    app.notify('error', '上下文预算需为 2000 到 1000000 的整数')
    return
  }
  savingDefaults.value = true
  try {
    await updateWorkspace(current.id, {
      default_temperature: temperature,
      default_max_tokens: maxTokens,
      context_budget_tokens: contextBudget,
    })
    await app.loadWorkspace(true)
    app.notify('success', '默认参数已保存')
  } catch (error) {
    app.notifyError(error)
  } finally {
    savingDefaults.value = false
  }
}

async function loadProviders(): Promise<void> {
  loadingProviders.value = true
  providerError.value = null
  try {
    const [providerList, modelList, tplList] = await Promise.all([
      listProviders(),
      listModels(),
      listProviderTemplates().catch(() => [] as ProviderTemplate[]),
      app.loadDefaultModel(),
    ])
    providers.value = providerList
    availableModels.value = modelList
    templates.value = tplList
    for (const provider of providers.value) {
      baseUrlDraft.value[provider.name] = provider.base_url
      if (!(provider.name in keyDraft.value)) keyDraft.value[provider.name] = ''
    }
    const def = app.defaultModel
    defaultModelDraft.value =
      def?.provider && def?.model ? `${def.provider}::${def.model}` : ''
  } catch (error) {
    providerError.value = errorMessage(error)
  } finally {
    loadingProviders.value = false
  }
}

watch(
  () => app.defaultModel,
  (def) => {
    defaultModelDraft.value =
      def?.provider && def?.model ? `${def.provider}::${def.model}` : ''
  },
  { immediate: true },
)

async function saveGlobalDefaultModel(): Promise<void> {
  if (!defaultModelDraft.value || savingDefaultModel.value) return
  const [provider, model] = defaultModelDraft.value.split('::')
  if (!provider || !model) return
  savingDefaultModel.value = true
  try {
    await setDefaultModel(provider, model)
    await app.loadDefaultModel()
    app.notify('success', `全局默认模型已设为 ${provider} / ${model}`)
  } catch (error) {
    app.notifyError(error)
  } finally {
    savingDefaultModel.value = false
  }
}

async function saveProvider(name: string): Promise<void> {
  const provider = providers.value.find((item) => item.name === name)
  if (!provider) return
  const payload: ProviderUpdate = {}
  const key = (keyDraft.value[name] ?? '').trim()
  const baseUrl = (baseUrlDraft.value[name] ?? '').trim()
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
    await loadProviders()
  } catch (error) {
    app.notifyError(error)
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
    if (res.ok) await loadProviders()
  } catch (error) {
    testResults.value[name] = { ok: false, message: errorMessage(error) }
  } finally {
    testingProvider.value = null
  }
}

async function applyTemplate(tpl: ProviderTemplate): Promise<void> {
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
    await loadProviders()
  } catch (error) {
    app.notifyError(error)
  } finally {
    creatingProvider.value = false
  }
}

async function handleDeleteProvider(name: string): Promise<void> {
  deletingProvider.value = name
  try {
    await deleteProvider(name)
    app.notify('success', `已删除自定义 Provider「${name}」`)
    await loadProviders()
  } catch (error) {
    app.notifyError(error)
  } finally {
    deletingProvider.value = null
  }
}

async function loadRuntimeServices(): Promise<void> {
  try {
    const cfg = await getRuntimeServices()
    servicesConfig.value = cfg
    embProtocol.value = cfg.embedding.protocol
    embBaseUrl.value = cfg.embedding.base_url
    embModel.value = cfg.embedding.model
    embApiKey.value = ''
    ocrEnabled.value = cfg.ocr.enabled
    ocrBaseUrl.value = cfg.ocr.base_url
    ocrModel.value = cfg.ocr.model
    ocrApiKey.value = ''
  } catch (error) {
    app.notifyError(error)
  }
}

async function saveRuntimeServices(): Promise<void> {
  savingServices.value = true
  reindexWarning.value = null
  try {
    const res = await updateRuntimeServices({
      embedding: {
        protocol: embProtocol.value,
        base_url: embBaseUrl.value.trim(),
        model: embModel.value.trim(),
        ...(embApiKey.value.trim() ? { api_key: embApiKey.value.trim() } : {}),
      },
      ocr: {
        enabled: ocrEnabled.value,
        base_url: ocrBaseUrl.value.trim(),
        model: ocrModel.value.trim(),
        ...(ocrApiKey.value.trim() ? { api_key: ocrApiKey.value.trim() } : {}),
      },
    })
    servicesConfig.value = res
    embApiKey.value = ''
    ocrApiKey.value = ''
    if (res.embedding_changed && res.indexed_file_count > 0) {
      reindexWarning.value = `Embedding 协议或模型已变更，当前有 ${res.indexed_file_count} 份已索引资料，请在资料库重建索引以避免向量维度不一致。`
    }
    app.notify('success', 'Embedding / OCR 运行时配置已热更新')
  } catch (error) {
    app.notifyError(error)
  } finally {
    savingServices.value = false
  }
}

async function runDiagnostics(): Promise<void> {
  runningDiagnostics.value = true
  try {
    diagnostics.value = await getSystemDiagnostics()
  } catch (error) {
    app.notifyError(error)
  } finally {
    runningDiagnostics.value = false
  }
}

onMounted(() => {
  void reloadWorkspace()
  void loadProviders()
  void loadRuntimeServices()
})
</script>

<template>
  <section class="settings-page">
    <header class="index-head">
      <div>
        <h1 class="index-head__title font-display">设置</h1>
        <p class="index-head__desc">管理模型供应商、全局默认模型与推理参数、外观主题与工作空间。</p>
      </div>
    </header>

    <div class="settings-layout">
      <nav class="settings-nav" aria-label="设置分区">
        <button
          v-for="sec in sections"
          :key="sec.id"
          type="button"
          class="settings-nav__item"
          :class="{ 'settings-nav__item--active': activeSection === sec.id }"
          @click="activeSection = sec.id"
        >
          <span>{{ sec.label }}</span>
          <UiBadge v-if="sec.id === 'providers'" tone="accent" mono>
            {{ configuredCount }}/{{ providers.length }}
          </UiBadge>
        </button>
      </nav>

      <div class="settings-main">
        <!-- Appearance Theme Switcher -->
        <section v-if="activeSection === 'appearance'" class="settings-section">
          <div class="section-intro">
            <h2 class="section-title">外观主题</h2>
            <p class="section-desc">
              在温润明亮的纸本工作室与精密冷调石墨暗色之间自由切换，实时生效并自动保存在本机。
            </p>
          </div>

          <div class="theme-cards">
            <button
              type="button"
              class="theme-card"
              :class="{ 'theme-card--active': app.theme === 'light' }"
              @click="app.setTheme('light')"
            >
              <div class="theme-preview theme-preview--light" aria-hidden="true">
                <div class="theme-preview__rail" />
                <div class="theme-preview__canvas">
                  <div class="theme-preview__bar" />
                  <div class="theme-preview__cards">
                    <span class="theme-preview__dot" />
                    <span class="theme-preview__line" />
                  </div>
                </div>
              </div>
              <div class="theme-card__meta">
                <strong>Alabaster Studio · 晨雾浅色</strong>
                <span>石膏纸面 + 深钴墨蓝 · 适合日间深度阅读与长文写作</span>
              </div>
            </button>

            <button
              type="button"
              class="theme-card"
              :class="{ 'theme-card--active': app.theme === 'dark' }"
              @click="app.setTheme('dark')"
            >
              <div class="theme-preview theme-preview--dark" aria-hidden="true">
                <div class="theme-preview__rail" />
                <div class="theme-preview__canvas">
                  <div class="theme-preview__bar" />
                  <div class="theme-preview__cards">
                    <span class="theme-preview__dot" />
                    <span class="theme-preview__line" />
                  </div>
                </div>
              </div>
              <div class="theme-card__meta">
                <strong>Obsidian Slate · 精密石墨暗色</strong>
                <span>中性冷石墨阶梯 + 冰川蓝光 · 适合夜间专注工作</span>
              </div>
            </button>
          </div>
        </section>

        <!-- Providers -->
        <section v-else-if="activeSection === 'providers'" class="settings-section">
          <div class="section-intro">
            <h2 class="section-title">模型供应商</h2>
            <p class="section-desc">
              API Key 仅保存在本机 <code>data/provider_config.json</code>，接口只返回掩码。
            </p>
          </div>

          <LoadingState v-if="loadingProviders" compact label="正在加载模型供应商…" />

          <div v-else-if="providerError" class="panel panel--error">
            <AppIcon name="alert" :size="16" />
            <div>
              <p class="panel--error__title">加载失败</p>
              <p class="panel--error__desc">{{ providerError }}</p>
            </div>
            <UiButton variant="ghost" size="sm" @click="loadProviders">重试</UiButton>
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
                  <input v-model="baseUrlDraft[provider.name]" type="text" class="input num" />
                </UiField>
                <UiField
                  v-if="provider.kind !== 'ollama'"
                  label="API Key"
                  :hint="provider.masked_key ? `当前已保存：${provider.masked_key}` : '留空保持原值'"
                >
                  <input
                    v-model="keyDraft[provider.name]"
                    type="password"
                    class="input num"
                    placeholder="输入新 API Key…"
                    autocomplete="off"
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
              <div v-if="templates.length" class="provider-actions" style="flex-wrap: wrap">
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

        <!-- Runtime Embedding & OCR Services -->
        <section v-else-if="activeSection === 'services'" class="settings-section">
          <div class="section-intro">
            <h2 class="section-title">Embedding 与 OCR 运行时热配置</h2>
            <p class="section-desc">
              支持切换至云端 OpenAI 兼容 <code>/v1/embeddings</code>（例如硅基流动 <code>BAAI/bge-m3</code>）与云端视觉 OCR，免去本机常驻 Ollama，保存即刻生效（密钥仅存本机 <code>data/runtime_services.json</code>，POSIX 下 <code>0600</code>）。
            </p>
          </div>

          <div v-if="reindexWarning" class="panel panel--error">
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
                  <select v-model="embProtocol" class="input">
                    <option value="ollama">Ollama 原生（/api/embed）</option>
                    <option value="openai">OpenAI 兼容（/v1/embeddings）</option>
                  </select>
                </UiField>
                <UiField label="Base URL">
                  <input v-model="embBaseUrl" type="text" class="input num" placeholder="https://api.siliconflow.cn/v1" />
                </UiField>
                <UiField label="模型名">
                  <input v-model="embModel" type="text" class="input num" placeholder="BAAI/bge-m3" />
                </UiField>
                <UiField
                  label="API Key（OpenAI 协议必填）"
                  :hint="servicesConfig?.embedding.masked_key ? `当前已保存：${servicesConfig.embedding.masked_key}` : '留空保持原值'"
                >
                  <input v-model="embApiKey" type="password" class="input num" placeholder="输入新 API Key…" autocomplete="off" />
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
                <label style="display:flex;align-items:center;gap:6px;font-size:13px;">
                  <input v-model="ocrEnabled" type="checkbox" />
                  启用扫描件 OCR
                </label>
              </div>
              <div class="provider-grid">
                <UiField label="Base URL（OpenAI 兼容 /v1）">
                  <input v-model="ocrBaseUrl" type="text" class="input num" />
                </UiField>
                <UiField label="视觉模型名">
                  <input v-model="ocrModel" type="text" class="input num" />
                </UiField>
                <UiField
                  label="API Key"
                  :hint="servicesConfig?.ocr.masked_key ? `当前已保存：${servicesConfig.ocr.masked_key}` : '留空保持原值'"
                >
                  <input v-model="ocrApiKey" type="password" class="input num" placeholder="输入新 API Key…" autocomplete="off" />
                </UiField>
              </div>
            </div>
          </div>

          <div class="section-actions">
            <UiButton variant="primary" size="sm" :loading="savingServices" @click="saveRuntimeServices">
              保存热配置
            </UiButton>
          </div>
        </section>

        <!-- Diagnostics -->
        <section v-else-if="activeSection === 'diagnostics'" class="settings-section">
          <div class="section-intro">
            <h2 class="section-title">系统健康检查</h2>
            <p class="section-desc">一键探测数据库、默认模型、Embedding、OCR 与 MCP 连接器的可达性与延迟。</p>
          </div>
          <div class="section-actions">
            <UiButton variant="primary" size="sm" :loading="runningDiagnostics" @click="runDiagnostics">
              立即检测
            </UiButton>
          </div>
          <div v-if="diagnostics" class="provider-list">
            <div v-for="item in diagnostics.checks" :key="item.key" class="provider-block">
              <div class="provider-block__head">
                <div class="provider-block__title">
                  <strong>{{ item.label }}</strong>
                  <UiBadge
                    :tone="item.status === 'ok' ? 'success' : item.status === 'error' ? 'danger' : item.status === 'warning' ? 'accent' : 'neutral'"
                  >
                    {{ item.status }}
                  </UiBadge>
                </div>
                <span class="num section-desc">{{ item.latency_ms }} ms</span>
              </div>
              <p class="section-desc" style="margin:0">{{ item.message }}</p>
            </div>
          </div>
        </section>

        <!-- Defaults -->
        <section v-else-if="activeSection === 'defaults'" class="settings-section">
          <div class="section-intro">
            <h2 class="section-title">默认模型与参数</h2>
            <p class="section-desc">
              当任务未单独指定模型、或选择「跟随工作空间默认」时，对话、后台执行与局部改写均使用此默认配置。
            </p>
          </div>

          <div class="default-model-box">
            <UiField
              label="工作空间默认模型"
              :hint="
                app.defaultModel?.provider && app.defaultModel?.model
                  ? app.defaultModel.explicit
                    ? `当前已明确指定为：${app.defaultModel.provider} / ${app.defaultModel.model}`
                    : `当前未显式指定，正自动回退到首个已配置模型：${app.defaultModel.provider} / ${app.defaultModel.model}`
                  : '尚未配置可用模型，请先在「模型 Provider」中配置 DeepSeek、OpenAI 或 Ollama'
              "
            >
              <div class="ws-form__row">
                <select
                  v-model="defaultModelDraft"
                  class="select"
                  :disabled="savingDefaultModel || availableModels.length === 0"
                >
                  <option value="" disabled>选择工作空间默认模型…</option>
                  <option
                    v-for="item in availableModels"
                    :key="`${item.provider}::${item.model}`"
                    :value="`${item.provider}::${item.model}`"
                  >
                    {{ item.provider }} / {{ item.model }}
                  </option>
                </select>
                <UiButton
                  variant="primary"
                  size="sm"
                  :disabled="savingDefaultModel || !defaultModelDraft"
                  :loading="savingDefaultModel"
                  @click="saveGlobalDefaultModel"
                >
                  设为默认
                </UiButton>
              </div>
            </UiField>
          </div>

          <div class="defaults-grid">
            <UiField label="默认温度（Temperature）" hint="范围 0 ~ 2，留空使用系统默认 (0.7)">
              <input v-model="defaultTemperatureDraft" type="number" step="0.1" min="0" max="2" class="input num" placeholder="0.7" />
            </UiField>
            <UiField label="默认最大输出（Max Tokens）" hint="范围 1 ~ 32000，系统默认 8192（思考模型会包含思维链开销）">
              <input v-model="defaultMaxTokensDraft" type="number" step="256" min="1" max="32000" class="input num" placeholder="8192" />
            </UiField>
            <UiField label="上下文预算（Tokens）" hint="范围 2000 ~ 1000000，控制单次请求的资料预算">
              <input v-model="contextBudgetDraft" type="number" step="1024" min="2000" max="1000000" class="input num" placeholder="32768" />
            </UiField>
          </div>

          <div class="section-actions">
            <UiButton variant="primary" size="sm" :loading="savingDefaults" @click="saveDefaults">
              保存默认参数
            </UiButton>
          </div>
        </section>

        <!-- Workspace -->
        <section v-else-if="activeSection === 'workspace'" class="settings-section">
          <div class="section-intro">
            <h2 class="section-title">工作空间</h2>
            <p class="section-desc">本地单用户工作空间的基本信息。</p>
          </div>

          <div v-if="workspace" class="ws-form">
            <UiField label="工作空间名称" :error="saveError">
              <div class="ws-form__row">
                <input v-model="workspaceName" type="text" class="input" />
                <UiButton variant="primary" size="sm" :disabled="!canSave" :loading="saving" @click="saveWorkspace">
                  保存名称
                </UiButton>
              </div>
            </UiField>

            <dl class="about-dl">
              <div>
                <dt>工作空间 ID</dt>
                <dd class="num">{{ workspace.id }}</dd>
              </div>
              <div>
                <dt>创建时间</dt>
                <dd class="num">{{ formatDateTime(workspace.created_at) }}</dd>
              </div>
            </dl>
          </div>
        </section>

        <!-- About -->
        <section v-else class="settings-section">
          <div class="section-intro">
            <h2 class="section-title">关于 mousehole</h2>
            <p class="section-desc">面向个人用户的本地优先 AI 工作空间。</p>
          </div>

          <dl class="about-dl">
            <div>
              <dt>界面版本</dt>
              <dd class="num">v{{ pkg.version }} · Atelier UI 2.0</dd>
            </div>
            <div>
              <dt>核心骨架</dt>
              <dd>工作空间 → 项目 → 任务 → 对话 / 成果</dd>
            </div>
            <div>
              <dt>数据位置</dt>
              <dd class="num">PostgreSQL · storage/ · data/provider_config.json · data/runtime_services.json</dd>
            </div>
          </dl>
        </section>
      </div>
    </div>
  </section>
</template>

<style scoped>
.settings-page {
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
}

.index-head {
  padding-bottom: var(--space-4);
  border-bottom: 1px solid var(--rule);
}

.index-head__title {
  margin: 0;
  font-size: var(--text-xl);
}

.index-head__desc {
  margin: 4px 0 0;
  font-size: var(--text-sm);
  color: var(--text-muted);
}

.settings-layout {
  display: grid;
  grid-template-columns: 220px minmax(0, 1fr);
  gap: var(--space-8);
  align-items: start;
}

.settings-nav {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding-right: var(--space-4);
  border-right: 1px solid var(--rule);
}

.settings-nav__item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 10px;
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--text-muted);
  font-size: var(--text-sm);
  text-align: left;
  cursor: pointer;
}

.settings-nav__item:hover {
  background: var(--bg-hover);
  color: var(--text);
}

.settings-nav__item--active {
  background: var(--accent-soft);
  color: var(--text);
  font-weight: 500;
}

.settings-main {
  max-width: 720px;
}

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

.test-result {
  font-size: var(--text-xs);
}

.test-result--ok {
  color: var(--success);
}

.test-result--fail {
  color: var(--danger);
}

.defaults-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 14px;
}

.default-model-box {
  padding-bottom: 18px;
  border-bottom: 1px solid var(--rule);
}

.ws-form {
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.ws-form__row {
  display: flex;
  gap: 8px;
  align-items: center;
}

.about-dl {
  margin: 0;
  border-top: 1px solid var(--rule);
}

.about-dl > div {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 0;
  border-bottom: 1px solid var(--rule);
  font-size: var(--text-sm);
}

.about-dl dt {
  color: var(--text-muted);
}

.about-dl dd {
  margin: 0;
  color: var(--text);
}

.theme-cards {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
}

.theme-card {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 14px;
  border: 1px solid var(--rule-strong);
  border-radius: var(--radius-lg);
  background: var(--bg-paper);
  text-align: left;
  cursor: pointer;
  transition:
    border-color var(--dur-2) var(--ease-out),
    box-shadow var(--dur-2) var(--ease-out),
    transform var(--dur-2) var(--ease-spring);
}

.theme-card:hover {
  border-color: var(--accent-border);
  transform: translateY(-2px);
  box-shadow: var(--shadow-md);
}

.theme-card--active {
  border-color: var(--accent);
  box-shadow: 0 0 0 3px var(--accent-soft);
}

.theme-preview {
  display: flex;
  height: 108px;
  border-radius: var(--radius-sm);
  overflow: hidden;
  border: 1px solid var(--rule);
}

.theme-preview--light {
  background: #f6f5f1;
}

.theme-preview--light .theme-preview__rail {
  width: 26%;
  background: #eeece5;
  border-right: 1px solid rgba(20, 22, 28, 0.08);
}

.theme-preview--light .theme-preview__bar {
  background: #ffffff;
  border-bottom: 1px solid rgba(20, 22, 28, 0.08);
}

.theme-preview--light .theme-preview__cards {
  background: #ffffff;
  border: 1px solid rgba(20, 22, 28, 0.08);
}

.theme-preview--light .theme-preview__dot {
  background: #2554ff;
}

.theme-preview--light .theme-preview__line {
  background: rgba(20, 22, 28, 0.14);
}

.theme-preview--dark {
  background: #0e1117;
}

.theme-preview--dark .theme-preview__rail {
  width: 26%;
  background: #0a0c11;
  border-right: 1px solid rgba(226, 235, 255, 0.09);
}

.theme-preview--dark .theme-preview__bar {
  background: #151923;
  border-bottom: 1px solid rgba(226, 235, 255, 0.09);
}

.theme-preview--dark .theme-preview__cards {
  background: #151923;
  border: 1px solid rgba(226, 235, 255, 0.1);
}

.theme-preview--dark .theme-preview__dot {
  background: #5e86ff;
}

.theme-preview--dark .theme-preview__line {
  background: rgba(226, 235, 255, 0.18);
}

.theme-preview__canvas {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.theme-preview__bar {
  height: 18px;
}

.theme-preview__cards {
  margin: 0 12px;
  padding: 12px;
  border-radius: 6px;
  display: flex;
  align-items: center;
  gap: 8px;
}

.theme-preview__dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
}

.theme-preview__line {
  flex: 1;
  height: 6px;
  border-radius: 99px;
}

.theme-card__meta {
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.theme-card__meta strong {
  font-size: var(--text-sm);
  color: var(--text);
}

.theme-card__meta span {
  font-size: var(--text-xs);
  color: var(--text-muted);
  line-height: 1.5;
}
</style>
