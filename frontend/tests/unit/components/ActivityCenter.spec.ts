// @vitest-environment happy-dom
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const mockApi = vi.hoisted(() => ({
  listActiveKnowledgeJobs: vi.fn(),
  listFiles: vi.fn(),
  retryFileIndex: vi.fn(),
  cancelFileIndex: vi.fn(),
}))

vi.mock('@/api/endpoints', () => mockApi)
vi.mock('vue-router', () => ({
  useRouter: () => ({ push: vi.fn() }),
}))

import ActivityCenter from '@/components/ActivityCenter.vue'

beforeEach(() => {
  vi.clearAllMocks()
  mockApi.listFiles.mockResolvedValue([])
})

describe('ActivityCenter', () => {
  it('renders knowledge polling error with a retry button instead of masking as empty state', async () => {
    mockApi.listActiveKnowledgeJobs.mockRejectedValueOnce(new Error('服务暂时不可用'))
    const pinia = createPinia()
    setActivePinia(pinia)

    const wrapper = mount(ActivityCenter, {
      global: {
        plugins: [pinia],
        stubs: {
          UiTooltip: { props: ['content', 'side', 'disabled'], template: '<div><slot /></div>' },
        },
      },
    })
    await flushPromises()

    mockApi.listActiveKnowledgeJobs.mockRejectedValueOnce(new Error('服务暂时不可用'))
    await wrapper.find('.activity__trigger').trigger('click')
    await flushPromises()

    expect(wrapper.find('.activity__error').exists()).toBe(true)
    expect(wrapper.text()).toContain('后台任务状态获取失败')
    expect(wrapper.text()).toContain('服务暂时不可用')
    expect(wrapper.text()).not.toContain('当前没有正在进行的索引或后台任务')

    // Retry succeeds and switches cleanly to empty state.
    mockApi.listActiveKnowledgeJobs.mockResolvedValueOnce([])
    await wrapper.find('.activity__error button').trigger('click')
    await flushPromises()

    expect(wrapper.find('.activity__error').exists()).toBe(false)
    expect(wrapper.text()).toContain('当前没有正在进行的索引或后台任务')
    wrapper.unmount()
  })
})
