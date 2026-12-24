// @vitest-environment happy-dom
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { describe, expect, it } from 'vitest'

import DiagnosticsSection from '@/components/settings/DiagnosticsSection.vue'
import ProviderSettingsSection from '@/components/settings/ProviderSettingsSection.vue'
import RuntimeServicesSection from '@/components/settings/RuntimeServicesSection.vue'

describe('DiagnosticsSection', () => {
  it('renders diagnostic items with status badges, latency and emits run', async () => {
    const wrapper = mount(DiagnosticsSection, {
      props: {
        running: false,
        diagnostics: {
          version: '0.9.3',
          overall: 'warning',
          checks: [
            { key: 'db', label: '数据库', status: 'ok', latency_ms: 4, message: 'PostgreSQL 正常' },
            { key: 'ocr', label: 'OCR 服务', status: 'warning', latency_ms: 120, message: '超时' },
          ],
        },
      },
    })
    expect(wrapper.text()).toContain('数据库')
    expect(wrapper.text()).toContain('4 ms')
    expect(wrapper.text()).toContain('OCR 服务')
    expect(wrapper.text()).toContain('超时')

    await wrapper.find('button').trigger('click')
    expect(wrapper.emitted('run')).toHaveLength(1)
  })
})

describe('RuntimeServicesSection', () => {
  it('renders reindex warning, OCR toggle, and emits save & update events', async () => {
    const wrapper = mount(RuntimeServicesSection, {
      props: {
        servicesConfig: {
          embedding: {
            protocol: 'openai',
            base_url: 'https://api.siliconflow.cn/v1',
            model: 'BAAI/bge-m3',
            masked_key: 'sk-***123',
            has_key: true,
            timeout_seconds: 120,
            overridden: true,
          },
          ocr: {
            enabled: true,
            base_url: 'http://127.0.0.1:11434/v1',
            model: 'qwen3-vl:4b-instruct',
            masked_key: '',
            has_key: false,
            timeout_seconds: 180,
            max_tokens: 4096,
            overridden: false,
          },
        },
        embProtocol: 'openai',
        embBaseUrl: 'https://api.siliconflow.cn/v1',
        embModel: 'BAAI/bge-m3',
        embApiKey: '',
        ocrEnabled: true,
        ocrBaseUrl: 'http://127.0.0.1:11434/v1',
        ocrModel: 'qwen3-vl:4b-instruct',
        ocrApiKey: '',
        saving: false,
        reindexWarning: 'Embedding 已切换，请重建索引。',
      },
    })
    expect(wrapper.text()).toContain('需要重建索引')
    expect(wrapper.text()).toContain('Embedding 已切换，请重建索引。')
    expect(wrapper.text()).toContain('已启用')

    const checkbox = wrapper.find('input[type="checkbox"]')
    await checkbox.setValue(false)
    expect(wrapper.emitted('update:ocrEnabled')).toEqual([[false]])

    const saveBtn = wrapper.findAll('button').find((b) => b.text().includes('保存热配置'))
    expect(saveBtn).toBeTruthy()
    await saveBtn!.trigger('click')
    expect(wrapper.emitted('save')).toHaveLength(1)
  })
})

describe('ProviderSettingsSection', () => {
  function mountProviders() {
    const pinia = createPinia()
    setActivePinia(pinia)
    return mount(ProviderSettingsSection, {
      props: {
        loading: false,
        error: null,
        providers: [
          {
            name: 'openai',
            label: 'OpenAI',
            kind: 'openai',
            base_url: 'https://api.openai.com/v1',
            configured: true,
            masked_key: 'sk-***abc',
            models: ['gpt-4o'],
            default_model: 'gpt-4o',
            is_builtin: true,
          },
          {
            name: 'mycustom',
            label: 'Custom One',
            kind: 'openai',
            base_url: 'http://127.0.0.1:8088/v1',
            configured: false,
            masked_key: '',
            models: ['local-model'],
            default_model: 'local-model',
            is_builtin: false,
          },
        ],
        templates: [
          {
            name: 'siliconflow',
            label: '硅基流动',
            base_url: 'https://api.siliconflow.cn/v1',
            models: ['Qwen/Qwen2.5-72B-Instruct'],
          },
        ],
      },
      global: { plugins: [pinia] },
    })
  }

  it('shows configured/unconfigured badges for provider entries', () => {
    const wrapper = mountProviders()
    expect(wrapper.text()).toContain('已配置')
    expect(wrapper.text()).toContain('未配置')
    expect(wrapper.text()).toContain('openai')
    expect(wrapper.text()).toContain('mycustom')
  })

  it('hides delete button for builtin providers and shows it for custom providers', () => {
    const wrapper = mountProviders()
    const blocks = wrapper.findAll('.provider-block')
    expect(blocks[0].findAll('button').some((b) => b.text() === '删除')).toBe(false)
    expect(blocks[1].findAll('button').some((b) => b.text() === '删除')).toBe(true)
  })

  it('fills custom provider form fields when clicking a template button', async () => {
    const wrapper = mountProviders()
    const tplBtn = wrapper.findAll('button').find((b) => b.text().includes('硅基流动'))
    expect(tplBtn).toBeTruthy()
    await tplBtn!.trigger('click')
    const slugInput = wrapper.find('input[placeholder="siliconflow"]')
    const urlInput = wrapper.find('input[placeholder="https://api.siliconflow.cn/v1"]')
    expect((slugInput.element as HTMLInputElement).value).toBe('siliconflow')
    expect((urlInput.element as HTMLInputElement).value).toBe('https://api.siliconflow.cn/v1')
  })
})
