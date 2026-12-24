// @vitest-environment happy-dom
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import LibrarySearchPanel from '@/components/library/LibrarySearchPanel.vue'

describe('LibrarySearchPanel', () => {
  it('renders degraded lexical fallback badge, reason, hits and emits actions', async () => {
    const hit = {
      chunk_id: 'c1',
      file_id: 'f1',
      filename: 'handbook.md',
      file_type: 'md',
      page_start: 2,
      page_end: 3,
      heading_path: '第一章 > 规则',
      block_type: 'paragraph',
      chunk_kind: 'auto' as const,
      snippet: '报销流程需在 5 个工作日内提交。',
      score: 0.9,
      vector_score: 0,
      keyword_score: 0.9,
    }
    const wrapper = mount(LibrarySearchPanel, {
      props: {
        results: {
          query: '报销流程',
          mode: 'lexical_fallback',
          degraded_reason: 'Embedding 服务暂不可用，已降级为词法检索',
          total: 1,
          items: [hit],
        },
        searching: false,
        error: null,
        creatingTask: false,
      },
    })
    expect(wrapper.text()).toContain('词法降级')
    expect(wrapper.text()).toContain('Embedding 服务暂不可用，已降级为词法检索')
    expect(wrapper.text()).toContain('handbook.md')
    expect(wrapper.text()).toContain('p.2-3')
    expect(wrapper.text()).toContain('第一章 > 规则')

    await wrapper.find('.search-hit').trigger('click')
    expect(wrapper.emitted('open-hit')).toEqual([[hit]])

    const createBtn = wrapper.findAll('button').find((b) => b.text().includes('带命中文件新建任务'))
    expect(createBtn).toBeTruthy()
    await createBtn!.trigger('click')
    expect(wrapper.emitted('create-task')).toHaveLength(1)
  })

  it('shows skeleton while searching and error panel with retry', async () => {
    const loadingWrapper = mount(LibrarySearchPanel, {
      props: { results: null, searching: true, error: null, creatingTask: false },
    })
    expect(loadingWrapper.find('.ui-skeleton').exists()).toBe(true)

    const errorWrapper = mount(LibrarySearchPanel, {
      props: { results: null, searching: false, error: '连接超时', creatingTask: false },
    })
    expect(errorWrapper.text()).toContain('连接超时')
    await errorWrapper.find('button').trigger('click')
    expect(errorWrapper.emitted('retry')).toHaveLength(1)
  })

  it('renders hybrid recall badge when mode is hybrid', () => {
    const wrapper = mount(LibrarySearchPanel, {
      props: {
        results: {
          query: '架构',
          mode: 'hybrid',
          degraded_reason: null,
          total: 1,
          items: [
            {
              chunk_id: 'c2',
              file_id: 'f2',
              filename: 'arch.md',
              file_type: 'md',
              page_start: 1,
              page_end: 1,
              heading_path: null,
              block_type: 'paragraph',
              chunk_kind: 'auto' as const,
              snippet: '采用模块化单体架构。',
              score: 0.95,
              vector_score: 0.9,
              keyword_score: 0.8,
            },
          ],
        },
        searching: false,
        error: null,
        creatingTask: false,
      },
    })
    expect(wrapper.text()).toContain('混合召回')
    expect(wrapper.text()).toContain('arch.md')
  })

  it('renders empty state when search succeeds with zero hits', () => {
    const wrapper = mount(LibrarySearchPanel, {
      props: {
        results: {
          query: '不存在的词',
          mode: 'hybrid',
          degraded_reason: null,
          total: 0,
          items: [],
        },
        searching: false,
        error: null,
        creatingTask: false,
      },
    })
    expect(wrapper.text()).toContain('没有命中相关片段')
    expect(wrapper.text()).not.toContain('带命中文件新建任务')
  })
})
