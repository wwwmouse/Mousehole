// @vitest-environment happy-dom
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'

import ModelControls from '@/components/ModelControls.vue'
import type { ModelInfo } from '@/api/types'
import { makeTask } from '../factories'

const updateTaskMock = vi.fn()
const updateWorkspaceMock = vi.fn()

vi.mock('@/api/endpoints', () => ({
  updateTask: (...args: unknown[]) => updateTaskMock(...args),
  updateWorkspace: (...args: unknown[]) => updateWorkspaceMock(...args),
  getWorkspace: vi.fn(),
  getDefaultModel: vi.fn(),
}))

const MODELS: ModelInfo[] = [
  { provider: 'deepseek', model: 'deepseek-chat', label: 'DeepSeek Chat' },
  { provider: 'openai', model: 'gpt-4o', label: 'GPT-4o' },
]

describe('ModelControls', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    updateTaskMock.mockReset()
    updateWorkspaceMock.mockReset()
  })

  afterEach(() => {
    document.body.innerHTML = ''
  })

  it('keeps panel open when opening real UiSelect portal, selects a model, and closes outside afterwards', async () => {
    const initialTask = makeTask({
      model_provider: 'deepseek',
      model_name: 'deepseek-chat',
    })
    const updatedTask = makeTask({
      model_provider: 'openai',
      model_name: 'gpt-4o',
    })
    updateTaskMock.mockResolvedValue(updatedTask)

    const wrapper = mount(ModelControls, {
      attachTo: document.body,
      props: {
        task: initialTask,
        models: MODELS,
      },
    })

    // 1. Open ModelControls panel
    await wrapper.find('.model-controls__trigger').trigger('click')
    expect(wrapper.find('.model-controls__panel').exists()).toBe(true)

    // 2. Open real reka-ui Select via pointerdown + synthetic document.body click
    //    (reproduces the real browser sequence when Select locks body pointer-events)
    const selectTrigger = wrapper.find('button.ui-select-trigger')
    expect(selectTrigger.exists()).toBe(true)
    await selectTrigger.trigger('pointerdown', { button: 0, pointerType: 'mouse' })
    await nextTick()
    document.body.dispatchEvent(new MouseEvent('click', { bubbles: true }))
    await nextTick()

    expect(wrapper.find('.model-controls__panel').exists()).toBe(true)
    const portalContent = document.body.querySelector('.ui-select-content')
    expect(portalContent).not.toBeNull()

    // 3. Clicking a real portaled option inside .ui-select-content must NOT
    //    dismiss the panel and must trigger updateTask with the new model
    const items = Array.from(document.body.querySelectorAll<HTMLElement>('.ui-select-item'))
    const openaiItem = items.find((el) => el.textContent?.includes('openai / gpt-4o'))
    expect(openaiItem).toBeDefined()

    openaiItem!.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true, button: 0 }))
    openaiItem!.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, button: 0 }))
    openaiItem!.dispatchEvent(new MouseEvent('click', { bubbles: true }))
    await nextTick()
    await Promise.resolve()
    await nextTick()

    expect(updateTaskMock).toHaveBeenCalledWith('task-1', {
      model_provider: 'openai',
      model_name: 'gpt-4o',
    })
    expect(wrapper.emitted('task-updated')?.[0]).toEqual([updatedTask])
    expect(wrapper.find('.model-controls__panel').exists()).toBe(true)
    expect(document.body.querySelector('.ui-select-content')).toBeNull()

    // 4. Once the select dropdown is closed, pointerdown outside closes the panel
    document.body.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true, button: 0 }))
    await nextTick()
    expect(wrapper.find('.model-controls__panel').exists()).toBe(false)

    wrapper.unmount()
  })
})
