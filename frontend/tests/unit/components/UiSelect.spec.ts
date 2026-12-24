// @vitest-environment happy-dom
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import UiSelect from '@/components/ui/UiSelect.vue'

describe('UiSelect', () => {
  it('renders selected option label and applies aria-label on trigger', () => {
    const wrapper = mount(UiSelect, {
      props: {
        modelValue: 'pdf',
        ariaLabel: '按格式筛选',
        options: [
          { value: '', label: '全部格式' },
          { value: 'pdf', label: 'PDF' },
          { value: 'md', label: 'Markdown' },
        ],
      },
    })
    const trigger = wrapper.find('button.ui-select-trigger')
    expect(trigger.exists()).toBe(true)
    expect(trigger.attributes('aria-label')).toBe('按格式筛选')
    expect(trigger.text()).toContain('PDF')
  })

  it('maps empty string value seamlessly without throwing', () => {
    const wrapper = mount(UiSelect, {
      props: {
        modelValue: '',
        ariaLabel: '格式',
        options: [
          { value: '', label: '全部格式' },
          { value: 'txt', label: 'TXT' },
        ],
      },
    })
    expect(wrapper.find('button.ui-select-trigger').text()).toContain('全部格式')
  })

  it('shows placeholder when current value is not in options', () => {
    const wrapper = mount(UiSelect, {
      props: {
        modelValue: 'missing',
        placeholder: '请选择项目',
        options: [{ value: 'p1', label: '项目 A' }],
      },
    })
    expect(wrapper.find('button.ui-select-trigger').text()).toContain('请选择项目')
  })

  it('applies compact class and disabled state', () => {
    const wrapper = mount(UiSelect, {
      props: {
        modelValue: 'active',
        compact: true,
        disabled: true,
        options: [{ value: 'active', label: '进行中' }],
      },
    })
    const trigger = wrapper.find('button.ui-select-trigger')
    expect(trigger.classes()).toContain('ui-select-trigger--compact')
    expect(trigger.attributes('data-disabled')).toBeDefined()
  })

  it('supports grouped options while displaying the active group item label', () => {
    const wrapper = mount(UiSelect, {
      props: {
        modelValue: 'openai::gpt-4o',
        ariaLabel: '模型选择',
        options: [
          { value: 'openai::gpt-4o', label: 'openai / gpt-4o', group: 'OpenAI' },
          { value: 'ollama::qwen2.5', label: 'ollama / qwen2.5', group: 'Ollama' },
        ],
      },
    })
    expect(wrapper.find('button.ui-select-trigger').text()).toContain('openai / gpt-4o')
  })

  it('updates rendered label reactively when modelValue prop changes', async () => {
    const wrapper = mount(UiSelect, {
      props: {
        modelValue: 'active',
        options: [
          { value: 'active', label: '进行中' },
          { value: 'completed', label: '已完成' },
        ],
      },
    })
    expect(wrapper.find('button.ui-select-trigger').text()).toContain('进行中')
    await wrapper.setProps({ modelValue: 'completed' })
    expect(wrapper.find('button.ui-select-trigger').text()).toContain('已完成')
  })
})
