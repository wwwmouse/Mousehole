// @vitest-environment happy-dom
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import FileIndexCard from '@/components/file-preview/FileIndexCard.vue'
import type { IndexJob } from '@/api/types'

function makeJob(overrides: Partial<IndexJob> = {}): IndexJob {
  return {
    id: 'job-1',
    file_id: 'file-1',
    status: 'completed',
    stage: 'done',
    total_pages: 242,
    processed_pages: 242,
    current_page: null,
    current_route: null,
    native_pages: 238,
    ocr_pages: 2,
    failed_pages: 2,
    total_chunks: 245,
    processed_chunks: 245,
    embedding_model: 'bge-m3',
    attempts: 1,
    max_attempts: 3,
    cancel_requested: false,
    retryable: false,
    error_code: null,
    retry_hint: null,
    error: null,
    started_at: '2026-12-20T00:00:00Z',
    completed_at: '2026-12-20T00:01:00Z',
    created_at: '2026-12-20T00:00:00Z',
    ...overrides,
  }
}

describe('FileIndexCard', () => {
  it('shows only reparse-and-index action when a completed PDF has failed pages', async () => {
    const wrapper = mount(FileIndexCard, {
      props: {
        indexJob: makeJob({ failed_pages: 2 }),
        indexBusy: false,
        indexError: null,
        canReparse: true,
      },
    })
    const buttons = wrapper.findAll('.kb-actions button')
    expect(buttons.map((b) => b.text())).toEqual(['重新解析并索引'])
    await buttons[0].trigger('click')
    expect(wrapper.emitted('reparse')).toHaveLength(1)
  })

  it('shows secondary reparse and rebuild actions when PDF has no failed pages', async () => {
    const wrapper = mount(FileIndexCard, {
      props: {
        indexJob: makeJob({ ocr_pages: 4, failed_pages: 0 }),
        indexBusy: false,
        indexError: null,
        canReparse: true,
      },
    })
    const buttons = wrapper.findAll('.kb-actions button')
    expect(buttons.map((b) => b.text())).toEqual(['重新解析', '重建索引'])
    await buttons[0].trigger('click')
    await buttons[1].trigger('click')
    expect(wrapper.emitted('reparse')).toHaveLength(1)
    expect(wrapper.emitted('start')).toHaveLength(1)
  })

  it('shows retry and reparse without a third duplicate button on failed PDFs', async () => {
    const wrapper = mount(FileIndexCard, {
      props: {
        indexJob: makeJob({ status: 'failed', retryable: true, failed_pages: 1 }),
        indexBusy: false,
        indexError: null,
        canReparse: true,
      },
    })
    const buttons = wrapper.findAll('.kb-actions button')
    expect(buttons.map((b) => b.text())).toEqual(['重试', '重新解析'])
    await buttons[0].trigger('click')
    await buttons[1].trigger('click')
    expect(wrapper.emitted('retry')).toHaveLength(1)
    expect(wrapper.emitted('reparse')).toHaveLength(1)
  })

  it('hides reparse button when canReparse is false', () => {
    const wrapper = mount(FileIndexCard, {
      props: {
        indexJob: makeJob({ failed_pages: 0 }),
        indexBusy: false,
        indexError: null,
        canReparse: false,
      },
    })
    expect(wrapper.findAll('.kb-actions button').map((b) => b.text())).toEqual(['重建索引'])
  })
})
